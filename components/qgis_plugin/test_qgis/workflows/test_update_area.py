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
import typing

import pytest
from qgis.core import QgsProject, QgsVectorLayer

from pinta_qgis_plugin.project.groups.job_layer_collection import JobLayerCollection
from pinta_qgis_plugin.workflows import update_area

if typing.TYPE_CHECKING:
    from pytest_mock import MockerFixture


@pytest.fixture
def make_layer() -> typing.Iterator[typing.Callable[[str | None], QgsVectorLayer]]:
    project = QgsProject.instance()

    def _make(collection_id: str | None) -> QgsVectorLayer:
        layer = QgsVectorLayer("Point?crs=EPSG:3067", "test", "memory")
        if collection_id is not None:
            layer.setCustomProperty(JobLayerCollection.COLLECTION_ID_KEY, collection_id)
        assert project.addMapLayer(layer) is layer
        return layer

    yield _make
    project.removeAllMapLayers()


def test_no_layer_in_edit_mode(make_layer: typing.Callable) -> None:
    make_layer("job_db")

    assert not JobLayerCollection.any_layer_in_edit_mode()


def test_job_layer_in_edit_mode(make_layer: typing.Callable) -> None:
    layer = make_layer("job_db")
    assert layer.startEditing()

    assert JobLayerCollection.any_layer_in_edit_mode()


def test_non_job_layer_in_edit_mode_is_ignored(make_layer: typing.Callable) -> None:
    assert make_layer("management").startEditing()
    assert make_layer(None).startEditing()

    assert not JobLayerCollection.any_layer_in_edit_mode()


def test_dissolve_blocked_in_edit_mode(mocker: "MockerFixture") -> None:
    mocker.patch.object(JobLayerCollection, "any_layer_in_edit_mode", return_value=True)
    m_client = mocker.patch.object(update_area.api_client, "get_api_client")
    m_warning = mocker.patch.object(update_area.MsgBar, "warning")

    update_area.start_dissolve_update_areas_workflow("1")

    m_client.assert_not_called()
    m_warning.assert_called_once()


def test_dissolve_started_when_not_in_edit_mode(mocker: "MockerFixture") -> None:
    mocker.patch.object(
        JobLayerCollection, "any_layer_in_edit_mode", return_value=False
    )
    m_client = mocker.patch.object(update_area.api_client, "get_api_client")

    update_area.start_dissolve_update_areas_workflow("1")

    m_client.return_value.start_dissolve_update_areas_workflow.assert_called_once_with(
        "1"
    )
