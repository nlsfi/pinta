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

from pytest_mock import MockerFixture

from pinta_qgis_plugin import plugin as plugin_module


def test_init_gui_adds_about_menu_and_unload_removes_it(
    mocker: MockerFixture,
) -> None:
    iface = mocker.patch.object(plugin_module, "iface")
    mocker.patch.object(plugin_module.custom_logging, "setup_loggers")
    mocker.patch.object(plugin_module, "manager")
    mocker.patch.object(plugin_module, "QAction")
    plugin = plugin_module.Plugin()

    plugin.initGui()
    iface.addPluginToMenu.assert_called_once()

    plugin.unload()
    iface.removePluginMenu.assert_called_once()


def test_show_about_opens_dialog(mocker: MockerFixture) -> None:
    mocker.patch.object(plugin_module, "iface")
    dialog_class = mocker.patch.object(plugin_module.about_dialog, "AboutDialog")
    plugin = plugin_module.Plugin()

    plugin.show_about()

    assert dialog_class.call_count == 1
    dialog_class.return_value.show.assert_called()
