# Copyright (c) 2026 National Land Survey of Finland
# (https://www.maanmittauslaitos.fi/en).
# This file is part of the Pinta.
# Licensed under the MIT License; see the repository LICENSE file.
import logging
import math
from collections.abc import Mapping, Sequence
from typing import Any

import geopandas
import numpy as np
import pandas as pd
from pinta_common import Settings
from pinta_db.job_db.models import reference
from pinta_db.primary_db.models import dem
from pinta_db_utils import model_utils
from shapely import wkt as shapely_wkt
from sqlmodel import Session

from pinta_processing import reader
from pinta_processing.reader import ogr

LOGGER = logging.getLogger(__name__)

LAKE_PART_LAYER = "lake_part"
SEA_PART_LAYER = "sea_part"

POLYGON_GEOMETRY_TYPES = ("Polygon", "MultiPolygon")

RASTER_FLAT_ELEVATION_TOLERANCE = 0.0

WORK_IDS_QUERY_PARAMETER = "work_ids"
BBOX_QUERY_PARAMETER = "bbox"
BBOX_CRS_QUERY_PARAMETER = "bbox-crs"


def find_mask_polygons(
    sources: Sequence[reader.OgrSource],
    area_of_interest: str | None = None,
    related_external_ids: Sequence[int] | None = None,
) -> list[dict[str, Any]]:
    """Read the given mask sources into polygons with the median z as elevation.

    Only (multi)polygons are kept, and they come out as single 2D polygons in
    the project CRS. Polygons outside `area_of_interest` (when given) and polygons
    without z values are dropped.

    Web sources are queried with the bounding box of `area_of_interest` (as a
    prefilter) and, when `related_external_ids` is non-empty, with the
    `work_ids` query parameter.
    """
    frame = reader.read_ogr_geodataframe(
        sources,
        query_parameters={
            **_related_external_ids_parameters(related_external_ids),
            **_bbox_parameters(area_of_interest),
        },
    )
    _warn_about_unknown_source_layers(frame)
    frame = _filter_to_polygons_only(frame)
    if area_of_interest is not None:
        frame = frame[frame.intersects(shapely_wkt.loads(area_of_interest))]

    polygons = []
    for _, row in frame.iterrows():
        if polygon := _build_mask_polygon_with_elevation(row):
            polygons.append(polygon)

    return polygons


def _related_external_ids_parameters(
    related_external_ids: Sequence[int] | None,
) -> dict[str, str]:
    if not related_external_ids:
        return {}
    return {WORK_IDS_QUERY_PARAMETER: ",".join(map(str, related_external_ids))}


def _bbox_parameters(area_of_interest: str | None) -> dict[str, str]:
    """Build the geoapi bbox of the area, in northing, easting axis order.

    The area is in the project CRS (EPSG:3067, easting, northing), which only
    differs from the geoapi CRS (EPSG:3903) in axis order.
    """
    if area_of_interest is None:
        return {}
    if int(Settings.DB_SRID) != ogr.GEOAPI_XY_SRID:
        message = (
            f"The geoapi bbox needs EPSG:{ogr.GEOAPI_XY_SRID}, got {Settings.DB_SRID}"
        )
        raise ValueError(message)
    min_x, min_y, max_x, max_y = shapely_wkt.loads(area_of_interest).bounds
    return {
        BBOX_QUERY_PARAMETER: f"{min_y},{min_x},{max_y},{max_x}",
        BBOX_CRS_QUERY_PARAMETER: ogr.GEOAPI_CRS_URI,
    }


def _warn_about_unknown_source_layers(frame: geopandas.GeoDataFrame) -> None:
    """Warn about sources whose label is not a known mask layer.

    A single-layer source is labelled with its configuration key, so a
    misnamed key hints at a misconfiguration.
    """
    known = {LAKE_PART_LAYER, SEA_PART_LAYER}
    unknown = sorted(set(frame[ogr.SOURCE_LAYER_NAME_COLUMN]) - known)
    if unknown:
        LOGGER.warning(
            "Mask sources %s are not named %s, check the configuration",
            unknown,
            sorted(known),
        )


def _filter_to_polygons_only(
    data_frame: geopandas.GeoDataFrame,
) -> geopandas.GeoDataFrame:
    """Reduce the sources to the single 2D polygons the masks are made of."""
    polygons = data_frame[
        data_frame.geometry.notna()
        & ~data_frame.geometry.is_empty
        & data_frame.geom_type.isin(POLYGON_GEOMETRY_TYPES)
    ]
    polygons = polygons.set_geometry(polygons.geometry.force_2d())
    return polygons.explode(index_parts=False)


def insert_update_area_suggestions_with_elevation(
    primary_session: Session,
    job_session: Session,
    sources: Sequence[reader.OgrSource],
    area_of_interest: str | None = None,
    related_external_ids: Sequence[int] | None = None,
) -> list[reference.UpdateAreaSuggestion]:
    """Insert a suggestion for every mask where the DEM differs from its elevation.

    Masks are checked independently so one mask the DEM cannot cover doesn't
    discard suggestions from every other mask. Successful suggestions are
    committed and any failures are raised.
    """
    suggestions = []
    failures: list[str] = []

    for polygon in find_mask_polygons(sources, area_of_interest, related_external_ids):
        try:
            suggestion = build_update_area_suggestions(primary_session, **polygon)
        except ValueError as error:
            centroid = shapely_wkt.loads(polygon["geom_wkt"]).centroid.wkt
            failures.append(f"{polygon['source_layer']} at {centroid}: {error}")
            continue

        if suggestion is not None:
            suggestions.append(suggestion)

    job_session.add_all(suggestions)
    job_session.commit()

    if failures:
        msg = (
            f"{len(failures)} mask(s) could not be checked against the DEM:\n"
            + "\n".join(failures)
        )
        raise ValueError(msg)

    return suggestions


def build_update_area_suggestions(
    primary_session: Session,
    geom_wkt: str,
    elevation: float,
    source_layer: str,
) -> reference.UpdateAreaSuggestion | None:
    """Build an update area suggestion if any DEM pixel differs from the elevation."""
    raster_pixels = _read_raster_values(primary_session, geom_wkt)
    if raster_pixels.size == 0:
        schema, table = model_utils.schema_and_table(dem.Dem)
        msg = (
            f"A {source_layer} mask has no elevations in "
            f"{schema}.{table}: every pixel inside it is nodata"
        )
        raise ValueError(msg)

    if matches_elevation(raster_pixels, elevation):
        return None

    return reference.UpdateAreaSuggestion(
        geom=f"SRID={Settings.DB_SRID};{geom_wkt}",
        elevation=elevation,
    )


def _read_raster_values(primary_session: Session, geom_wkt: str) -> np.ndarray:
    schema, table = model_utils.schema_and_table(dem.Dem)
    dataset = reader.PostgisReader(schema, table, primary_session, geom_wkt).process(
        None
    )

    valid = ~np.isnan(dataset.array)
    if dataset.nodata is not None and not math.isnan(dataset.nodata):
        valid &= dataset.array != dataset.nodata
    return dataset.array[valid]


def matches_elevation(
    pixels: np.ndarray,
    elevation: float,
    tolerance: float = RASTER_FLAT_ELEVATION_TOLERANCE,
) -> bool:
    """Return True when every pixel equals the elevation within the tolerance."""
    return bool(np.all(np.abs(pixels - elevation) <= tolerance))


def _build_mask_polygon_with_elevation(row: Mapping[str, Any]) -> dict[str, Any] | None:
    geometry, source_layer = row[ogr.GEOMETRY_COLUMN], row[ogr.SOURCE_LAYER_NAME_COLUMN]

    elevation = row[ogr.ELEVATION_COLUMN]
    if pd.isna(elevation):
        LOGGER.info(
            "Skipping a %s polygon at %s: it has no z values",
            source_layer,
            geometry.centroid.wkt,
        )
        return None

    return {
        "geom_wkt": geometry.wkt,
        "elevation": float(elevation),
        "source_layer": source_layer,
    }
