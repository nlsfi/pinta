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
import logging
import typing

import qgis_plugin_tools
from qgis.PyQt.QtWidgets import QAction
from qgis.utils import iface as utils_iface
from qgis_plugin_tools.tools import custom_logging, version
from qgis_plugin_tools.tools.decorations import log_if_fails
from qgis_plugin_tools.tools.i18n import tr
from qgis_plugin_tools.utils import window_utils

import pinta_qgis_plugin
from pinta_qgis_plugin import env
from pinta_qgis_plugin.api import api_client, notifications
from pinta_qgis_plugin.project import manager
from pinta_qgis_plugin.ui import about_dialog
from pinta_qgis_plugin.utils import messages

if typing.TYPE_CHECKING:
    from qgis.gui import QgisInterface

LOGGER = logging.getLogger(__name__)

iface = typing.cast("QgisInterface", utils_iface)


class Plugin:
    """QGIS Plugin Implementation."""

    def __init__(self) -> None:
        self._teardown_loggers = lambda: None
        self._about_action: QAction | None = None
        self._about_dialog: about_dialog.AboutDialog | None = None
        self._window_title_updater: typing.Callable[[], None] | None = None

    def initGui(self) -> None:  # noqa: N802
        """Init gui."""
        global iface  # noqa: PLW0602

        self._teardown_loggers = custom_logging.setup_loggers(
            pinta_qgis_plugin.__name__,
            qgis_plugin_tools.__name__,
            message_log_name=tr("Pinta plugin"),
        )

        self._about_action = QAction(tr("About Pinta"), iface.mainWindow())
        self._about_action.triggered.connect(self.show_about)
        iface.addPluginToMenu(tr("Pinta"), self._about_action)

        plugin_version = "development" if env.IS_DEVELOPMENT_MODE else version.version()
        self._window_title_updater = window_utils.create_window_title_updater(
            plugin_version
        )
        iface.mainWindow().windowTitleChanged.connect(self._window_title_updater)

        listener = notifications.get_event_listener()
        listener.workflow_event.connect(messages.show_workflow_result)
        api_client.get_api_client().workflow_started.connect(listener.ensure_connected)

        if hasattr(iface, "initializationCompleted"):
            iface.initializationCompleted.connect(self.iface_initialization_completed)

        if env.IS_DEVELOPMENT_MODE:
            self.iface_initialization_completed()
        LOGGER.info("Plugin initialized")

    def unload(self) -> None:
        """Unload plugin."""
        if self._window_title_updater is not None:
            iface.mainWindow().windowTitleChanged.disconnect(self._window_title_updater)
            self._window_title_updater = None
        listener = notifications.get_event_listener()
        listener.stop()
        listener.workflow_event.disconnect(messages.show_workflow_result)
        api_client.get_api_client().workflow_started.disconnect(
            listener.ensure_connected
        )
        manager.clean_project()
        if self._about_action is not None:
            iface.removePluginMenu(tr("Pinta"), self._about_action)
            self._about_action.deleteLater()
            self._about_action = None
        if self._about_dialog is not None:
            self._about_dialog.close()
            self._about_dialog.deleteLater()
            self._about_dialog = None
        self._teardown_loggers()
        self._teardown_loggers = lambda: None

    @log_if_fails
    def iface_initialization_completed(self) -> None:
        """Executed after initializationCompleted signal is emitted."""
        manager.initialize_project()

    @log_if_fails
    def show_about(self) -> None:
        """Open the About Pinta dialog."""
        if self._about_dialog is not None:
            self._about_dialog.close()
            self._about_dialog.deleteLater()
        self._about_dialog = about_dialog.AboutDialog(iface.mainWindow())
        self._about_dialog.show()
