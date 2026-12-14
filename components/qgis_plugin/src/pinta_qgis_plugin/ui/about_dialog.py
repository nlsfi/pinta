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

import html
import logging
from typing import Any

from qgis.core import QgsApplication, QgsTask
from qgis.PyQt.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)
from qgis_plugin_tools.tools.i18n import tr
from qgis_plugin_tools.tools.messages import MsgBar
from qgis_plugin_tools.tools.version import version as plugin_version

from pinta_qgis_plugin.api import api_client
from pinta_qgis_plugin.utils import feature_flags, versions

LOGGER = logging.getLogger(__name__)


class FetchVersionsTask(QgsTask):
    """Fetches component versions from the backend off the main thread."""

    def __init__(self) -> None:
        super().__init__(
            tr("Fetching Pinta component versions"), QgsTask.Flag.CanCancel
        )
        self.versions: dict[str, Any] = {}
        self.error: Exception | None = None

    def run(self) -> bool:
        """Fetch versions; the outcome is stored on the task."""
        try:
            self.versions = api_client.get_api_client().get_versions()
        except Exception as error:  # noqa: BLE001
            self.error = error
            return False
        return True


class AboutDialog(QDialog):
    """Dialog listing Pinta component versions."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("About Pinta"))
        self.resize(700, 450)
        self._task: FetchVersionsTask | None = None
        self._rows: list[tuple[str, str, str]] = []
        self._flags = feature_flags.build_feature_flag_rows()

        self._status_label = QLabel(self)
        self._status_label.setWordWrap(True)
        self._browser = QTextBrowser(self)
        self._browser.setFrameShape(QFrame.Shape.NoFrame)

        self._copy_button = QPushButton(tr("Copy to clipboard"), self)
        self._copy_button.clicked.connect(self.copy_to_clipboard)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        buttons.addButton(self._copy_button, QDialogButtonBox.ButtonRole.ActionRole)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(self._status_label)
        layout.addWidget(self._browser)
        layout.addWidget(buttons)

        self._populate({})
        self._start_fetch()

    def copy_to_clipboard(self) -> None:
        """Copy both sections to the clipboard as tab-separated text."""
        QApplication.clipboard().setText(
            versions.report_to_text(self._rows, self._flags)
        )
        MsgBar.info(tr("Copied to clipboard"), success=True)

    def done(self, result: int) -> None:
        """Cancel a pending fetch when the dialog closes."""
        if self._task is not None:
            self._task.cancel()
            self._task = None
        super().done(result)

    def _start_fetch(self) -> None:
        self._status_label.setText(tr("Fetching versions from backend..."))
        task = FetchVersionsTask()
        task.taskCompleted.connect(lambda: self._on_fetched(task))
        task.taskTerminated.connect(lambda: self._on_fetched(task))
        self._task = task
        QgsApplication.taskManager().addTask(task)

    def _on_fetched(self, task: FetchVersionsTask) -> None:
        if task is not self._task:
            return
        self._task = None
        if task.error is None:
            self._status_label.setText("")
            self._populate(task.versions)
            return
        LOGGER.warning("Could not fetch component versions: %s", task.error)
        self._status_label.setText(
            tr("Backend versions could not be fetched: {}", str(task.error))
        )

    def _populate(self, backend_versions: dict[str, Any]) -> None:
        self._rows = versions.build_rows(backend_versions, plugin_version())
        versions_title = html.escape(tr("Versions"))
        feature_flags_title = html.escape(tr("Feature flags"))
        self._browser.setText(
            f"<h3>{versions_title}</h3>"
            + _table(self._rows)
            + f"<h3>{feature_flags_title}</h3>"
            + (_table(self._flags.rows) if self._flags.rows else _note(self._flags))
        )


def _table(rows: list[tuple[str, str, str]]) -> str:
    cells = "".join(
        "<tr>" + "".join(f"<td>{html.escape(text)}</td>" for text in row) + "</tr>"
        for row in rows
    )
    return f'<table cellspacing="0" cellpadding="4">{cells}</table>'


def _note(flags: feature_flags.FeatureFlagsResult) -> str:
    return f"<p>{html.escape(flags.message)}</p>"
