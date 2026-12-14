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

from pathlib import Path

import pytest
from pinta_common import exceptions, feature_flag_registry
from pinta_common.feature_flag_registry import FeatureFlag
from pytest_mock import MockerFixture

from pinta_qgis_plugin.utils import feature_flags, versions


@pytest.fixture
def default_dir(tmp_path: Path, mocker: MockerFixture) -> Path:
    mocker.patch.object(
        feature_flags.resources,
        "plugin_path",
        side_effect=lambda name: str(tmp_path / name),
    )
    return tmp_path


@pytest.fixture
def production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PINTA_DEVELOPMENT_MODE", "0")
    monkeypatch.delenv(feature_flags.FEATURE_FLAG_ENV_VAR, raising=False)


@pytest.fixture
def declared(mocker: MockerFixture) -> list[FeatureFlag]:
    flags = [FeatureFlag("FLAG_A", "a flag")]
    mocker.patch.object(feature_flag_registry, "list_flags", return_value=flags)
    mocker.patch.object(FeatureFlag, "enabled", False)
    return flags


@pytest.mark.usefixtures("production")
def test_env_var_path_is_used(
    default_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    custom = tmp_path / "custom.json"
    custom.write_text("{}")
    (default_dir / feature_flags.FEATURE_FLAG_FILE_NAME).write_text("{}")
    monkeypatch.setenv(feature_flags.FEATURE_FLAG_ENV_VAR, str(custom))

    assert feature_flags.resolve_feature_flag_file()[0] == custom


@pytest.mark.usefixtures("production")
def test_default_file_is_used_without_env_var(default_dir: Path) -> None:
    default = default_dir / feature_flags.FEATURE_FLAG_FILE_NAME
    default.write_text("{}")

    assert feature_flags.resolve_feature_flag_file()[0] == default


@pytest.mark.usefixtures("production", "default_dir")
def test_missing_default_file_is_a_note(default_dir: Path) -> None:
    result = feature_flags.build_feature_flag_rows()

    assert result.rows == []
    assert "not found" in result.message
    assert str(default_dir / feature_flags.FEATURE_FLAG_FILE_NAME) in result.message


@pytest.mark.usefixtures("production", "default_dir")
def test_missing_env_var_file_is_a_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = tmp_path / "missing.json"
    monkeypatch.setenv(feature_flags.FEATURE_FLAG_ENV_VAR, str(missing))

    result = feature_flags.build_feature_flag_rows()

    assert result.rows == []
    assert str(missing) in result.message


@pytest.mark.usefixtures("production", "declared")
def test_rows_are_built_from_declared_flags(
    default_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (default_dir / feature_flags.FEATURE_FLAG_FILE_NAME).write_text("{}")
    monkeypatch.setattr(feature_flags.os, "environ", dict(feature_flags.os.environ))

    result = feature_flags.build_feature_flag_rows()

    assert result.rows == [("FLAG_A", "a flag", "Disabled")]
    assert result.message == ""


@pytest.mark.usefixtures("declared")
def test_development_mode_without_file_lists_flags(
    default_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PINTA_DEVELOPMENT_MODE", "1")
    monkeypatch.delenv(feature_flags.FEATURE_FLAG_ENV_VAR, raising=False)

    assert default_dir.exists()
    assert len(feature_flags.build_feature_flag_rows().rows) == 1


@pytest.mark.usefixtures("production")
def test_flag_error_is_returned_as_message(
    default_dir: Path, mocker: MockerFixture
) -> None:
    (default_dir / feature_flags.FEATURE_FLAG_FILE_NAME).write_text("{}")
    error = exceptions.MissingFeatureFlagError(Path("x.json"), ["FLAG_A"])
    mocker.patch.object(feature_flags.importlib, "import_module", side_effect=error)

    result = feature_flags.build_feature_flag_rows()

    assert result.rows == []
    assert result.message == str(error)


def test_report_to_text_has_both_sections() -> None:
    text = versions.report_to_text(
        [("a", "b", "c")], feature_flags.FeatureFlagsResult([("F", "d", "Enabled")])
    )

    assert text == "Versions\na\tb\tc\n\nFeature flags\nF\td\tEnabled"


def test_report_to_text_shows_message_without_rows() -> None:
    text = versions.report_to_text(
        [("a", "b", "c")], feature_flags.FeatureFlagsResult(message="not found")
    )

    assert text.endswith("Feature flags\nnot found")
