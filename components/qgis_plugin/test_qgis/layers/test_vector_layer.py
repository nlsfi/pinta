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
from unittest.mock import MagicMock

import pytest
from pytest_mock import MockerFixture
from qgis.core import QgsDataSourceUri, QgsVectorLayer

from pinta_qgis_plugin.exceptions import LayerCreationError
from pinta_qgis_plugin.layers import config, vector_layer
from pinta_qgis_plugin.project.config import management_layers

PROVIDER = "postgres"


@pytest.fixture
def mock_uri():
    uri = MagicMock()
    uri.uri.return_value = "postgres://test"
    return uri


@pytest.fixture
def production_area_layer(
    mocker: MockerFixture, mock_uri: MagicMock, empty_multipolygon_layer: QgsVectorLayer
) -> QgsVectorLayer:
    fake_layer = empty_multipolygon_layer
    fake_layer.setName("Production area")
    mocker.patch.object(
        vector_layer,
        "_create_qgs_vector_layer",
        autospec=True,
        return_value=fake_layer,
    )
    return fake_layer


def test_create_layer_with_valid_layer_returns_layer(
    mock_uri: MagicMock,
    production_area_layer: QgsVectorLayer,
):
    result = vector_layer.create_vector_layer(
        management_layers.PRODUCTION_AREA, PROVIDER, mock_uri
    )

    assert result is production_area_layer
    mock_uri.setDataSource.assert_called_once_with(
        "management", "production_area", "geom"
    )
    mock_uri.setKeyColumn.assert_called_once_with("id")
    mock_uri.setWkbType.assert_called_once()
    mock_uri.setSrid.assert_called_once_with("3067")
    assert production_area_layer.readOnly() is False


def test_create_layer_honors_read_only_config(
    mock_uri: MagicMock,
    production_area_layer: QgsVectorLayer,
):
    read_only_config = config.VectorLayerConfig(
        schema="management",
        table_name="production_area",
        layer_name="Production area",
        layer_id="production_area",
        key_column="id",
        wkb_type=management_layers.PRODUCTION_AREA.wkb_type,
        read_only=True,
    )

    vector_layer.create_vector_layer(read_only_config, PROVIDER, mock_uri)

    assert production_area_layer.readOnly() is True


def test_create_layer_uses_provided_uri(
    mock_uri: MagicMock,
    production_area_layer: QgsVectorLayer,
):
    vector_layer.create_vector_layer(
        management_layers.PRODUCTION_AREA, PROVIDER, mock_uri
    )

    vector_layer._create_qgs_vector_layer.assert_called_once_with(
        mock_uri, management_layers.PRODUCTION_AREA.layer_name, PROVIDER
    )


def test_create_layer_sets_layer_id(production_area_layer: QgsVectorLayer):
    uri = MagicMock(spec=QgsDataSourceUri)
    uri.uri.return_value = "postgres://test"
    vector_layer.create_vector_layer(management_layers.PRODUCTION_AREA, PROVIDER, uri)

    assert (
        production_area_layer.customProperty(config.PINTA_LAYER_ID)
        == management_layers.PRODUCTION_AREA.layer_id
    )


def test_create_layer_sets_field_aliases(mocker: MockerFixture, mock_uri: MagicMock):
    layer = QgsVectorLayer(
        "MultiPolygon?field=id:integer&field=name:string", "", "memory"
    )
    mocker.patch.object(
        vector_layer,
        "_create_qgs_vector_layer",
        autospec=True,
        return_value=layer,
    )
    layer_config = config.VectorLayerConfig(
        schema="management",
        table_name="production_area",
        layer_name="Production area",
        layer_id="production_area",
        key_column="id",
        wkb_type=management_layers.PRODUCTION_AREA.wkb_type,
        aliases={
            "id": "Identifier",
            "name": "Name",
            "missing": "Missing",
        },
    )

    vector_layer.create_vector_layer(layer_config, PROVIDER, mock_uri)

    assert layer.attributeAlias(layer.fields().lookupField("id")) == "Identifier"
    assert layer.attributeAlias(layer.fields().lookupField("name")) == "Name"


def test_create_layer_sets_value_maps(mocker: MockerFixture, mock_uri: MagicMock):
    layer = QgsVectorLayer(
        "MultiPolygon?field=id:integer&field=status:string", "", "memory"
    )
    mocker.patch.object(
        vector_layer,
        "_create_qgs_vector_layer",
        autospec=True,
        return_value=layer,
    )
    layer_config = config.VectorLayerConfig(
        schema="management",
        table_name="production_area",
        layer_name="Production area",
        layer_id="production_area",
        key_column="id",
        wkb_type=management_layers.PRODUCTION_AREA.wkb_type,
        value_maps=[
            config.ValueMapConfig(
                field_name="status",
                value_map={"Not started": "not_started", "Completed": "completed"},
            )
        ],
    )

    vector_layer.create_vector_layer(layer_config, PROVIDER, mock_uri)

    widget = layer.editorWidgetSetup(layer.fields().lookupField("status"))
    assert widget.type() == "ValueMap"
    assert widget.config() == {
        "map": [{"not_started": "Not started"}, {"completed": "Completed"}]
    }


def test_create_layer_sets_default_value_expressions(
    mocker: MockerFixture, mock_uri: MagicMock
):
    layer = QgsVectorLayer(
        "MultiPolygon?field=id:string&field=name:string", "", "memory"
    )
    mocker.patch.object(
        vector_layer,
        "_create_qgs_vector_layer",
        autospec=True,
        return_value=layer,
    )
    layer_config = config.VectorLayerConfig(
        schema="user_data",
        table_name="update_area",
        layer_name="Update area",
        layer_id="update_area",
        key_column="id",
        wkb_type=management_layers.PRODUCTION_AREA.wkb_type,
        default_expressions={"id": "uuid('WithoutBraces')"},
    )

    vector_layer.create_vector_layer(layer_config, PROVIDER, mock_uri)

    default_value = layer.defaultValueDefinition(layer.fields().lookupField("id"))
    assert default_value.expression() == "uuid('WithoutBraces')"


def test_create_layer_field_configuration_wins_over_qml_style(
    mocker: MockerFixture, mock_uri: MagicMock
):
    """Field configuration set in code must survive the QML style load.

    loadNamedStyle resets the style categories missing from the QML file (field
    defaults, form config, ...), so the style must be applied before any field
    configuration set in code.
    """
    layer = QgsVectorLayer(
        "MultiPolygon?field=id:string&field=dirty:boolean", "", "memory"
    )
    mocker.patch.object(
        vector_layer,
        "_create_qgs_vector_layer",
        autospec=True,
        return_value=layer,
    )
    style_path = (
        Path(vector_layer.__file__).parent.parent
        / "resources"
        / "styles"
        / "update_area.qml"
    )
    assert style_path.exists()
    layer_config = config.VectorLayerConfig(
        schema="user_data",
        table_name="update_area",
        layer_name="Update area",
        layer_id="update_area",
        key_column="id",
        wkb_type=management_layers.PRODUCTION_AREA.wkb_type,
        style_path=style_path,
        read_only_fields=["dirty"],
        default_expressions={"id": "uuid('WithoutBraces')"},
    )

    vector_layer.create_vector_layer(layer_config, PROVIDER, mock_uri)

    fields = layer.fields()
    id_index = fields.lookupField("id")
    default_value = layer.defaultValueDefinition(id_index)
    assert default_value.expression() == "uuid('WithoutBraces')"
    form_config = layer.editFormConfig()
    assert form_config.readOnly(id_index)
    assert form_config.readOnly(fields.lookupField("dirty"))


def test_create_layer_with_invalid_layer_raises_exception(
    mocker: MockerFixture,
):
    mock_layer = MagicMock()
    mock_layer.isValid.return_value = False
    mocker.patch.object(
        vector_layer,
        "_create_qgs_vector_layer",
        autospec=True,
        return_value=mock_layer,
    )

    with pytest.raises(vector_layer.LayerCreationError):
        vector_layer.create_vector_layer(
            management_layers.PRODUCTION_AREA,
            PROVIDER,
            MagicMock(spec=QgsDataSourceUri),
        )

    mock_layer.setReadOnly.assert_not_called()


def test_only_related_external_ids_of_production_area_is_editable(
    mocker: MockerFixture, mock_uri: MagicMock
):
    layer = QgsVectorLayer(
        "MultiPolygon?field=id:string&field=name:string"
        "&field=database_name:string&field=processing_status:string"
        "&field=processing_status_last_updated:string"
        "&field=related_external_ids:string",
        "Production area",
        "memory",
    )

    mocker.patch.object(vector_layer, "_create_qgs_vector_layer", return_value=layer)

    vector_layer.create_vector_layer(
        management_layers.PRODUCTION_AREA, PROVIDER, mock_uri
    )

    form_config = layer.editFormConfig()
    read_only = {
        field.name(): form_config.readOnly(index)
        for index, field in enumerate(layer.fields())
    }
    assert read_only.pop("related_external_ids") is False
    assert all(read_only.values())
    index = layer.fields().lookupField("related_external_ids")
    assert layer.editorWidgetSetup(index).type() == "List"


@pytest.fixture
def oapif_config() -> config.OapifLayerConfig:
    return config.OapifLayerConfig(
        layer_name="Lake parts",
        layer_id="lake_part",
        base_url="https://host/collections/mttj",
        type_name="lake_part",
        crs_name="EPSG:3067",
        url_parameters={"feature_type": "lake_part"},
        min_scale=50000,
    )


def test_create_oapif_layer_builds_uri_and_returns_read_only_layer(
    mocker: MockerFixture,
    oapif_config: config.OapifLayerConfig,
    empty_multipolygon_layer: QgsVectorLayer,
):
    mock_create = mocker.patch.object(
        vector_layer,
        "_create_qgs_vector_layer",
        autospec=True,
        return_value=empty_multipolygon_layer,
    )

    result = vector_layer.create_oapif_layer(oapif_config)

    uri, name, provider = mock_create.call_args.args
    assert (name, provider) == ("Lake parts", "oapif")
    assert uri.param("url") == "https://host/collections/mttj?feature_type=lake_part"
    assert uri.param("typename") == "lake_part"
    assert uri.param("srsname") == "EPSG:3067"
    assert uri.param("restrictToRequestBBOX") == "1"
    assert result.readOnly()
    assert result.hasScaleBasedVisibility()
    assert result.customProperty(config.PINTA_LAYER_ID) == "lake_part"


def test_create_oapif_layer_with_invalid_layer_raises(
    mocker: MockerFixture, oapif_config: config.OapifLayerConfig
):
    mocker.patch.object(
        vector_layer,
        "_create_qgs_vector_layer",
        autospec=True,
        return_value=QgsVectorLayer("", "invalid", "oapif"),
    )

    with pytest.raises(LayerCreationError):
        vector_layer.create_oapif_layer(oapif_config)
