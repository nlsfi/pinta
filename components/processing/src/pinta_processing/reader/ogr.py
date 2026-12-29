# Copyright (c) 2026 National Land Survey of Finland
# (https://www.maanmittauslaitos.fi/en).
# This file is part of the Pinta.
# Licensed under the MIT License; see the repository LICENSE file.

import dataclasses
import logging
import os
import urllib.parse
from collections.abc import Mapping, Sequence

import geopandas
import pandas as pd
from pinta_common import MASK_OGR_ENV_PREFIX, Settings

from pinta_processing import core, exceptions

LOGGER = logging.getLogger(__name__)

GEOMETRY_COLUMN = "geom"

# Records the layer each row was read from.
SOURCE_LAYER_NAME_COLUMN = "source_layer"

# QGIS style suffix used in configuration to pick a single layer out of a
# multi layer source, e.g. `/data/masks.gpkg|layername=buildings`. GDAL has no
# such convention of its own.
LAYER_SEPARATOR = "|layername="


@dataclasses.dataclass(frozen=True)
class OgrSource:
    """One vector data source to read.

    `data_source` is handed to GDAL/OGR verbatim, so anything the installed
    drivers understand works.
    """

    data_source: str
    layer: str | None = None  # None reads every spatial layer of the source
    # Labels the rows of a source that yields a single layer and has no explicit
    # `layer`, e.g. a web service whose layer name is generic.
    name: str | None = None


class OgrReader(core.Stage):
    """Read the given vector data sources as a single vector dataset."""

    def __init__(self, sources: Sequence[OgrSource], crs: str | None = None) -> None:
        super().__init__()
        self.sources = sources
        self.crs = crs

    @staticmethod
    def sources_from_environment() -> list[OgrSource]:
        """Return the vector sources configured in environment variables."""
        return [
            dataclasses.replace(
                parse_ogr_source(value), name=variable.removeprefix(MASK_OGR_ENV_PREFIX)
            )
            for variable, value in sorted(os.environ.items())
            if variable.startswith(MASK_OGR_ENV_PREFIX) and value.strip()
        ]

    def process(self, data: core.StageReturnType) -> core.VectorDataset:  # noqa: ARG002
        """Read the data sources into a VectorDataset."""
        return core.VectorDataset(
            geodataframe=read_ogr_geodataframe(self.sources, crs=self.crs)
        )


def parse_ogr_source(value: str) -> OgrSource:
    """Split a configured source string into a data source and a layer.

    Everything before `|layername=` is the GDAL/OGR data source and is kept
    verbatim; the suffix, when present, names a single layer to read.
    """
    data_source, separator, layer = value.strip().partition(LAYER_SEPARATOR)
    if separator and not layer.strip():
        raise exceptions.OgrSourceError(
            source=value, reason=f"layer name after {LAYER_SEPARATOR!r} is empty"
        )
    return OgrSource(
        data_source=data_source.strip(),
        layer=layer.strip() if separator else None,
    )


def add_query_parameters(data_source: str, query_parameters: Mapping[str, str]) -> str:
    """Set query string parameters on a web data source.

    Existing parameters of the same name are replaced and the others are kept
    as they are. Other kinds of data sources, such as files, are returned as is.
    """
    if not query_parameters or not data_source.startswith(("http://", "https://")):
        return data_source

    parts = urllib.parse.urlsplit(data_source)
    pairs = [
        pair
        for pair in parts.query.split("&")
        if pair
        and urllib.parse.unquote_plus(pair.partition("=")[0]) not in query_parameters
    ]
    pairs.extend(
        f"{urllib.parse.quote_plus(name)}={urllib.parse.quote_plus(value, safe=',')}"
        for name, value in query_parameters.items()
    )
    return urllib.parse.urlunsplit(parts._replace(query="&".join(pairs)))


def read_ogr_geodataframe(
    sources: Sequence[OgrSource],
    crs: str | None = None,
    query_parameters: Mapping[str, str] | None = None,
) -> geopandas.GeoDataFrame:
    """Read every given data source into a single GeoDataFrame.

    Each source is reprojected into the project CRS (unless
    `crs` argument overrides it) and the sources are stacked into
    one frame holding the union of all their attributes. Every row records the
    layer it came from; a source with a `name` and a single layer is labelled
    with that name instead of the layer's own name.

    `query_parameters` are added to the query string of web sources.
    """
    target_crs = crs if crs is not None else f"EPSG:{Settings.DB_SRID}"

    frames = []
    for configured_source in sources:
        source = dataclasses.replace(
            configured_source,
            data_source=add_query_parameters(
                configured_source.data_source, query_parameters or {}
            ),
        )
        layers = _find_layers(source)
        for layer in layers:
            use_name = source.name and source.layer is None and len(layers) == 1
            label = source.name if use_name and source.name else layer
            frames.append(_read_layer(source, layer, label, target_crs))
    if not frames:
        LOGGER.warning("No vector data sources given, returning an empty frame")
        return _empty_geodataframe(target_crs)

    combined = pd.concat(frames, ignore_index=True, join="outer")
    return geopandas.GeoDataFrame(combined, geometry=GEOMETRY_COLUMN, crs=target_crs)


def _find_layers(source: OgrSource) -> list[str]:
    if source.layer is not None:
        return [source.layer]

    try:
        layers = geopandas.list_layers(source.data_source)
    except Exception as error:
        raise exceptions.OgrSourceError(
            source=source.data_source, reason=str(error)
        ) from error

    layers_with_geometry = [
        str(name)
        for name, geometry_type in zip(
            layers["name"], layers["geometry_type"], strict=True
        )
        if pd.notna(geometry_type)
    ]
    if not layers_with_geometry:
        raise exceptions.OgrSourceError(
            source=source.data_source,
            reason="source has no layers with geometries",
        )
    LOGGER.info("Reading layers %s of %s", layers_with_geometry, source.data_source)
    return layers_with_geometry


def _read_layer(
    source: OgrSource, layer: str, label: str, target_crs: str
) -> geopandas.GeoDataFrame:
    """Read one layer through GDAL and normalize it into the target CRS."""
    description = f"{source.data_source} (layer {layer!r})"
    try:
        frame = geopandas.read_file(source.data_source, layer=layer)
    except Exception as error:
        raise exceptions.OgrSourceError(
            source=description, reason=str(error)
        ) from error

    if not isinstance(frame, geopandas.GeoDataFrame):
        raise exceptions.OgrSourceError(
            source=description, reason="layer has no geometry"
        )

    _check_not_truncated(source.data_source, frame, description)

    if frame.crs is None:
        raise exceptions.OgrSourceError(
            source=description,
            reason=f"source has no CRS, it cannot be reprojected into {target_crs}",
        )
    if frame.crs != target_crs:
        frame = frame.to_crs(target_crs)

    if frame.geometry.name != GEOMETRY_COLUMN and GEOMETRY_COLUMN in frame.columns:
        raise exceptions.OgrSourceError(
            source=description,
            reason=(
                f"source has an attribute named {GEOMETRY_COLUMN!r}, which "
                "collides with the geometry column of the combined frame"
            ),
        )
    if SOURCE_LAYER_NAME_COLUMN in frame.columns:
        raise exceptions.OgrSourceError(
            source=description,
            reason=(
                f"source has an attribute named {SOURCE_LAYER_NAME_COLUMN!r}, which "
                "collides with the layer column of the combined frame"
            ),
        )

    frame = frame.rename_geometry(GEOMETRY_COLUMN)
    frame[SOURCE_LAYER_NAME_COLUMN] = label
    return frame


def _check_not_truncated(
    data_source: str, frame: geopandas.GeoDataFrame, description: str
) -> None:
    """Fail when a web service result reached the `limit` query parameter.

    Plain GeoJSON reads do not page, so such a result may be incomplete.
    """
    if not data_source.startswith(("http://", "https://")):
        return
    values = urllib.parse.parse_qs(urllib.parse.urlparse(data_source).query).get(
        "limit", []
    )
    if values and values[-1].isdecimal() and len(frame) >= int(values[-1]):
        raise exceptions.OgrSourceError(
            source=description,
            reason=f"result has {len(frame)} features, reaching the limit "
            f"{values[-1]}, so it may be truncated",
        )


def _empty_geodataframe(crs: str) -> geopandas.GeoDataFrame:
    """Return an empty frame holding the columns every read produces."""
    return geopandas.GeoDataFrame(
        {
            GEOMETRY_COLUMN: geopandas.GeoSeries([], crs=crs),
            SOURCE_LAYER_NAME_COLUMN: pd.Series([], dtype="str"),
        },
        geometry=GEOMETRY_COLUMN,
        crs=crs,
    )
