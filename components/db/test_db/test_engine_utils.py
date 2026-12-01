# Copyright (c) 2026 National Land Survey of Finland
# (https://www.maanmittauslaitos.fi/en).
# This file is part of the Pinta.
# Licensed under the MIT License; see the repository LICENSE file.

from pinta_db_utils.engine_utils import Credentials


def test_connection_string_with_credentials():
    credentials = Credentials("usr", "pw", "db.example", "5432", "pinta")

    assert (
        credentials.get_connection_string()
        == "postgresql+psycopg://usr:pw@db.example:5432/pinta"
    )


def test_connection_string_without_credentials_has_no_user_or_password():
    credentials = Credentials(None, None, "db.example", "5432", "pinta")

    assert (
        credentials.get_connection_string()
        == "postgresql+psycopg://db.example:5432/pinta"
    )


def test_connection_string_with_role():
    credentials = Credentials("usr", "pw", "db.example", "5432", "pinta", "some_role")

    assert credentials.get_connection_string().endswith("?options=-crole=some_role")
