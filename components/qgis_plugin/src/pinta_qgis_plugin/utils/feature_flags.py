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

import importlib
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from pinta_common import settings
from pinta_common.exceptions import FeatureFlagError
from qgis_plugin_tools.tools import resources
from qgis_plugin_tools.tools.i18n import tr

LOGGER = logging.getLogger(__name__)

FEATURE_FLAG_FILE_NAME = "pinta-feature-flags.json"
FEATURE_FLAG_ENV_VAR = "PINTA_FEATURE_FLAG_CONFIG"


@dataclass(frozen=True)
class FeatureFlagsResult:
    """Feature flag rows, or a message explaining why there are none."""

    rows: list[tuple[str, str, str]] = field(default_factory=list)
    message: str = ""


def resolve_feature_flag_file() -> tuple[Path | None, str]:
    """Locate the feature flag config file.

    Returns the file if it exists (otherwise None) and a description of the
    checked location for the UI.
    """
    if env_value := os.environ.get(FEATURE_FLAG_ENV_VAR):
        path = Path(env_value)
        checked = tr("{} (from {})", str(path), FEATURE_FLAG_ENV_VAR)
    else:
        path = Path(resources.plugin_path(FEATURE_FLAG_FILE_NAME))
        checked = tr("{} ({} is not set)", str(path), FEATURE_FLAG_ENV_VAR)
    return (path if path.is_file() else None), checked


def build_feature_flag_rows() -> FeatureFlagsResult:
    """Build (name, description, value) rows for the declared feature flags."""
    path, checked = resolve_feature_flag_file()
    if path is None and not settings.Settings.DEVELOPMENT_MODE:
        return FeatureFlagsResult(
            message=tr("Feature flags file not found: {}", checked)
        )
    if path is not None:
        os.environ[FEATURE_FLAG_ENV_VAR] = str(path)

    try:
        # Imported lazily: the registry is created on import and needs the file
        importlib.import_module("pinta_common.flags")
        registry = importlib.import_module("pinta_common.feature_flag_registry")
        declared = registry.list_flags()
        rows = [
            (
                flag.name,
                flag.description,
                tr("Enabled") if flag.enabled else tr("Disabled"),
            )
            for flag in declared
        ]
    except FeatureFlagError as error:
        LOGGER.warning("Could not read feature flags: %s", error)
        return FeatureFlagsResult(message=str(error))
    return FeatureFlagsResult(rows=rows)
