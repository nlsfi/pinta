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
import numpy as np
import pandas as pd
import shapely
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

# Median of all z values of the feature geometry, NaN if it has none.
ELEVATION_COLUMN = "elevation"

DEFAULT_PAGE_SIZE = 10
# Safety cap against a service that never runs out of pages.
MAX_PAGES = 1000

PAGE_SIZE_QUERY_PARAMETER = "limit"
PAGE_OFFSET_QUERY_PARAMETER = "offset"
BBOX_CRS_QUERY_PARAMETER = "bbox-crs"
FEATURE_ID_COLUMN = "id"

# The geoapi serves ETRS-TM35FIN coordinates in northing, easting order
# (EPSG:3903) without declaring it in the payload.
GEOAPI_CRS_URI = "http://www.opengis.net/def/crs/EPSG/0/3903"
# Same datum as EPSG:3903, with the easting, northing axis order.
GEOAPI_XY_SRID = 3067
GEOAPI_XY_CRS = f"EPSG:{GEOAPI_XY_SRID}"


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

    `query_parameters` are added to the query string of web sources. Web sources
    are read page by page (`limit` is the page size) until they run out of
    features. A web source queried with the geoapi `bbox-crs` (EPSG:3903) has
    its coordinates axis swapped into EPSG:3067 before the reprojection.
    Every row gets the median of the z values of its geometry in the
    `elevation` column (NaN when the geometry has no z).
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
        layers = geopandas.list_layers(_first_page_url(source.data_source))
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
    if _is_web_source(source.data_source):
        frame = _read_pages(source.data_source, layer, description)
    else:
        frame = _read_frame(source.data_source, layer, description)

    if _is_axis_swapped_geoapi_source(source.data_source):
        frame = _swap_axes(frame)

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

    if ELEVATION_COLUMN in frame.columns:
        raise exceptions.OgrSourceError(
            source=description,
            reason=(
                f"source has an attribute named {ELEVATION_COLUMN!r}, which "
                "collides with the elevation column of the combined frame"
            ),
        )

    frame = frame.rename_geometry(GEOMETRY_COLUMN)
    frame[SOURCE_LAYER_NAME_COLUMN] = label
    frame[ELEVATION_COLUMN] = _median_elevations(frame.geometry)
    return frame


def _median_elevations(geometries: geopandas.GeoSeries) -> np.ndarray:
    """Return the median z of all coordinates of each geometry, NaN if no z."""
    medians = np.full(len(geometries), np.nan)
    for index, geometry in enumerate(geometries.values):
        if geometry is None or geometry.is_empty or not geometry.has_z:
            continue
        z_values = shapely.get_coordinates(geometry, include_z=True)[:, 2]
        z_values = z_values[~np.isnan(z_values)]
        if z_values.size:
            medians[index] = np.median(z_values)
    return medians


def _is_web_source(data_source: str) -> bool:
    return data_source.startswith(("http://", "https://"))


def _query_values(data_source: str) -> dict[str, list[str]]:
    return urllib.parse.parse_qs(urllib.parse.urlsplit(data_source).query)


def _page_size(data_source: str) -> int:
    values = _query_values(data_source).get(PAGE_SIZE_QUERY_PARAMETER, [])
    if values and values[-1].isdecimal() and int(values[-1]) > 0:
        return int(values[-1])
    return DEFAULT_PAGE_SIZE


def _page_url(data_source: str, offset: int) -> str:
    return add_query_parameters(
        data_source,
        {
            PAGE_SIZE_QUERY_PARAMETER: str(_page_size(data_source)),
            PAGE_OFFSET_QUERY_PARAMETER: str(offset),
        },
    )


def _first_page_url(data_source: str) -> str:
    return _page_url(data_source, 0) if _is_web_source(data_source) else data_source


def _read_frame(
    data_source: str, layer: str, description: str
) -> geopandas.GeoDataFrame:
    try:
        frame = geopandas.read_file(data_source, layer=layer)
    except Exception as error:
        raise exceptions.OgrSourceError(
            source=description, reason=str(error)
        ) from error

    if not isinstance(frame, geopandas.GeoDataFrame):
        raise exceptions.OgrSourceError(
            source=description, reason="layer has no geometry"
        )
    return frame


def _read_pages(
    data_source: str, layer: str, description: str
) -> geopandas.GeoDataFrame:
    """Read a web source page by page with `offset` until a short page.

    The service reports no total, so the end is a page with fewer features than
    the page size. A service ignoring `offset` or never ending fails instead of
    silently truncating or looping.
    """
    page_size = _page_size(data_source)
    pages: list[geopandas.GeoDataFrame] = []
    previous_ids: tuple | None = None
    for page_number in range(MAX_PAGES):
        page = _read_frame(
            _page_url(data_source, page_number * page_size), layer, description
        )
        if page.empty:
            if not pages:
                pages.append(page)
            break
        pages.append(page)

        if FEATURE_ID_COLUMN in page.columns:
            ids = (page[FEATURE_ID_COLUMN].iloc[0], page[FEATURE_ID_COLUMN].iloc[-1])
            if ids == previous_ids:
                raise exceptions.OgrSourceError(
                    source=description,
                    reason="the service returned the same page twice, "
                    "it seems to ignore the offset parameter",
                )
            previous_ids = ids
        if len(page) < page_size:
            break
    else:
        raise exceptions.OgrSourceError(
            source=description,
            reason=f"result has more than {MAX_PAGES} pages of {page_size} features",
        )

    non_empty = [page for page in pages if not page.empty]
    if not non_empty:
        LOGGER.info("Read no features from %s", description)
        return pages[0]

    frame = geopandas.GeoDataFrame(
        pd.concat(non_empty, ignore_index=True),
        geometry=non_empty[0].geometry.name,
        crs=non_empty[0].crs,
    )
    if FEATURE_ID_COLUMN in frame.columns:
        frame = frame.drop_duplicates(subset=FEATURE_ID_COLUMN, ignore_index=True)
    LOGGER.info(
        "Read %d features in %d pages from %s", len(frame), len(non_empty), description
    )
    return frame


def _is_axis_swapped_geoapi_source(data_source: str) -> bool:
    return _is_web_source(data_source) and _query_values(data_source).get(
        BBOX_CRS_QUERY_PARAMETER, []
    )[-1:] == [GEOAPI_CRS_URI]


def _swap_axes(frame: geopandas.GeoDataFrame) -> geopandas.GeoDataFrame:
    """Turn northing, easting coordinates into EPSG:3067 easting, northing.

    EPSG:3903 and EPSG:3067 share the datum, so this is an axis swap and not a
    reprojection. Z values are kept.
    """

    def swap(coordinates: np.ndarray) -> np.ndarray:
        return coordinates[:, [1, 0, *range(2, coordinates.shape[1])]]

    frame = frame.copy()
    frame[frame.geometry.name] = shapely.transform(
        frame.geometry.values, swap, include_z=True
    )
    return frame.set_crs(GEOAPI_XY_CRS, allow_override=True)


def _empty_geodataframe(crs: str) -> geopandas.GeoDataFrame:
    """Return an empty frame holding the columns every read produces."""
    return geopandas.GeoDataFrame(
        {
            GEOMETRY_COLUMN: geopandas.GeoSeries([], crs=crs),
            SOURCE_LAYER_NAME_COLUMN: pd.Series([], dtype="str"),
            ELEVATION_COLUMN: pd.Series([], dtype="float64"),
        },
        geometry=GEOMETRY_COLUMN,
        crs=crs,
    )
