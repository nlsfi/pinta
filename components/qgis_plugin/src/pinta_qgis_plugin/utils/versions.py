# Copyright (C) 2026 Pinta QGIS Plugin Contributors.
#
#
# This file is part of Pinta QGIS Plugin.
#
# Pinta QGIS Plugin is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 2 of the License, or
# (at your option) any later version.
#
# Pinta QGIS Plugin is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with Pinta QGIS Plugin.  If not, see <https://www.gnu.org/licenses/>.

from collections.abc import Mapping
from typing import Any

from qgis_plugin_tools.tools.i18n import tr

from pinta_qgis_plugin.utils.feature_flags import FeatureFlagsResult

PLUGIN_VERSION_KEY = "qgis_plugin_version"


def _components() -> dict[str, tuple[str, str]]:
    return {
        PLUGIN_VERSION_KEY: (
            tr("QGIS plugin"),
            tr("Pinta user interface"),
        ),
        "backend_image_tag": (tr("Backend"), tr("REST API for running workflows")),
        "dags_version": (tr("Workflows"), tr("Airflow workflow definitions")),
        "processing_image_tag": (
            tr("Processing"),
            tr("Point cloud and raster processing"),
        ),
        "db_component_version": (
            tr("Database"),
            tr("Database models and migrations"),
        ),
        "db_version": (
            tr("Database schema"),
            tr("Applied migration revision of the database"),
        ),
    }


def build_rows(
    versions: Mapping[str, Any], plugin_version: str
) -> list[tuple[str, str, str]]:
    """Build (name, description, version) rows for the known and reported components."""
    components = _components()
    values = {**versions, PLUGIN_VERSION_KEY: plugin_version}
    rows = [
        (name, description, str(values[key]))
        for key, (name, description) in components.items()
        if key in values
    ]
    rows.extend(
        (key, "", str(value)) for key, value in values.items() if key not in components
    )
    return rows


def rows_to_text(rows: list[tuple[str, str, str]]) -> str:
    """Format rows as tab-separated lines."""
    return "\n".join("\t".join(row) for row in rows)


def report_to_text(
    version_rows: list[tuple[str, str, str]], flags: FeatureFlagsResult
) -> str:
    """Format the versions and feature flags sections, each under its header."""
    flags_body = rows_to_text(flags.rows) if flags.rows else flags.message
    return (
        f"{tr('Versions')}\n{rows_to_text(version_rows)}\n\n"
        f"{tr('Feature flags')}\n{flags_body}"
    )
