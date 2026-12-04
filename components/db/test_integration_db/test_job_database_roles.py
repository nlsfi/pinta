# Copyright (c) 2026 National Land Survey of Finland
# (https://www.maanmittauslaitos.fi/en).
# This file is part of the Pinta.
# Licensed under the MIT License; see the repository LICENSE file.

import os
import uuid
from collections.abc import Iterator

import pytest
import sqlmodel

from pinta_db_test_utils import db_utils
from pinta_db_utils import database_utils, engine_utils

_BACKEND_ROLE = os.environ["DB_JOB_BACKEND_ROLE"]


def _database_owner(db_name: str) -> str | None:
    with engine_utils.get_autocommit_connection(
        db_utils.get_job_admin_credentials("postgres")
    ) as connection:
        return connection.execute(
            sqlmodel.text(
                "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = :name"
            ),
            {"name": db_name},
        ).scalar_one_or_none()


@pytest.fixture
def airflow_created_db() -> Iterator[str]:
    """Create a job database as the airflow user and drop it after the test."""
    db_name = f"job_roles_{uuid.uuid4().hex[:8]}"
    with engine_utils.get_autocommit_connection(
        db_utils.get_job_airflow_credentials("postgres")
    ) as connection:
        database_utils.initialize_db_from_template(
            connection, db_name, owner=_BACKEND_ROLE
        )
    yield db_name
    db_utils.drop_job_databases([db_name])


def test_airflow_creates_database_owned_by_backend_role(airflow_created_db: str):
    assert _database_owner(airflow_created_db) == _BACKEND_ROLE


def test_backend_can_drop_database_created_by_airflow(airflow_created_db: str):
    with engine_utils.get_autocommit_connection(
        db_utils.get_job_backend_credentials("postgres")
    ) as connection:
        database_utils.drop_database(connection, airflow_created_db)

    assert _database_owner(airflow_created_db) is None
