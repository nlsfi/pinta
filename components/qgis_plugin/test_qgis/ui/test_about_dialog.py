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
from pytestqt.qtbot import QtBot
from qgis.PyQt.QtWidgets import QApplication

from pinta_qgis_plugin import exceptions
from pinta_qgis_plugin.api import api_client
from pinta_qgis_plugin.ui import about_dialog


def test_fetch_task_stores_versions(mocker: MockerFixture) -> None:
    client = mocker.Mock()
    client.get_versions.return_value = {"db_version": "0.3.0"}
    mocker.patch.object(api_client, "get_api_client", return_value=client)
    task = about_dialog.FetchVersionsTask()

    assert task.run() is True
    assert task.versions == {"db_version": "0.3.0"}


def test_fetch_task_stores_error(mocker: MockerFixture) -> None:
    error = exceptions.ApiConnectionError(ConnectionError("boom"))
    client = mocker.Mock()
    client.get_versions.side_effect = error
    mocker.patch.object(api_client, "get_api_client", return_value=client)
    task = about_dialog.FetchVersionsTask()

    assert task.run() is False
    assert task.error is error


def test_dialog_shows_backend_versions_and_copies(
    mocker: MockerFixture, qtbot: QtBot
) -> None:
    mocker.patch.object(
        about_dialog.feature_flags,
        "build_feature_flag_rows",
        return_value=about_dialog.feature_flags.FeatureFlagsResult(
            [("FLAG_A", "desc", "Enabled")]
        ),
    )
    mocker.patch.object(about_dialog.QgsApplication, "taskManager")
    dialog = about_dialog.AboutDialog()
    qtbot.addWidget(dialog)
    task = dialog._task
    assert task is not None
    task.versions = {"db_version": "0.3.0"}

    dialog._on_fetched(task)
    dialog.copy_to_clipboard()

    assert "0.3.0" in dialog._browser.toPlainText()
    assert "0.3.0" in QApplication.clipboard().text()
    assert "Feature flags" in dialog._browser.toPlainText()
    assert "FLAG_A\tdesc\tEnabled" in QApplication.clipboard().text()


def test_dialog_shows_error_and_keeps_plugin_row(
    mocker: MockerFixture, qtbot: QtBot
) -> None:
    mocker.patch.object(about_dialog.QgsApplication, "taskManager")
    dialog = about_dialog.AboutDialog()
    qtbot.addWidget(dialog)
    task = dialog._task
    assert task is not None
    task.error = RuntimeError("down")

    dialog._on_fetched(task)

    assert "down" in dialog._status_label.text()
    assert len(dialog._rows) == 1


def test_closing_dialog_cancels_pending_task_and_ignores_its_result(
    mocker: MockerFixture, qtbot: QtBot
) -> None:
    mocker.patch.object(about_dialog.QgsApplication, "taskManager")
    dialog = about_dialog.AboutDialog()
    qtbot.addWidget(dialog)
    task = dialog._task
    assert task is not None

    dialog.reject()
    dialog._on_fetched(task)

    assert dialog._task is None
    assert len(dialog._rows) == 1
