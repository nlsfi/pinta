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

from pinta_qgis_plugin.config import database


def test_get_database_uri_with_unset_credentials_leaves_username_and_password_empty(
    mocker: MockerFixture,
) -> None:
    mocker.patch.object(database.env, "PINTA_DB_EDITOR_USER", None)
    mocker.patch.object(database.env, "PINTA_DB_EDITOR_PASSWORD", None)

    uri = database.get_database_uri()

    assert uri.username() == ""
    assert uri.password() == ""


def test_get_job_database_uri_with_unset_credentials_leaves_username_and_password_empty(
    mocker: MockerFixture,
) -> None:
    mocker.patch.object(database.env, "PINTA_JOB_DB_EDITOR_USER", None)
    mocker.patch.object(database.env, "PINTA_JOB_DB_EDITOR_PASSWORD", None)

    uri = database.get_job_database_uri("job_db")

    assert uri.database() == "job_db"
    assert uri.username() == ""
    assert uri.password() == ""


def test_get_database_uri_with_credentials_sets_username_and_password(
    mocker: MockerFixture,
) -> None:
    mocker.patch.object(database.env, "PINTA_DB_EDITOR_USER", "editor")
    mocker.patch.object(database.env, "PINTA_DB_EDITOR_PASSWORD", "secret")

    uri = database.get_database_uri()

    assert uri.username() == "editor"
    assert uri.password() == "secret"


def test_get_job_database_uri_with_credentials_sets_username_and_password(
    mocker: MockerFixture,
) -> None:
    mocker.patch.object(database.env, "PINTA_JOB_DB_EDITOR_USER", "editor")
    mocker.patch.object(database.env, "PINTA_JOB_DB_EDITOR_PASSWORD", "secret")

    uri = database.get_job_database_uri("job_db")

    assert uri.username() == "editor"
    assert uri.password() == "secret"
