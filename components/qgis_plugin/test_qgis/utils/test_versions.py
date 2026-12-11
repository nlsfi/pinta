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

from pinta_qgis_plugin.utils import versions


def test_build_rows_orders_known_components_and_keeps_unknown() -> None:
    rows = versions.build_rows(
        {"db_version": "0.3.0", "extra": "1", "qgis_plugin_version": "9"}, "0.1.1"
    )

    assert [row[2] for row in rows] == ["0.1.1", "0.3.0", "1"]
    assert rows[-1][:2] == ("extra", "")


def test_build_rows_without_backend_versions_has_plugin_row() -> None:
    assert len(versions.build_rows({}, "0.1.1")) == 1


def test_rows_to_text_is_tab_separated() -> None:
    lines = versions.rows_to_text([("a", "b", "c")]).splitlines()

    assert lines == ["a\tb\tc"]
