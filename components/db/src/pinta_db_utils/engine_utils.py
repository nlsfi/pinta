# Copyright (c) 2026 National Land Survey of Finland
# (https://www.maanmittauslaitos.fi/en).
# This file is part of the Pinta.
# Licensed under the MIT License; see the repository LICENSE file.
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

import sqlalchemy
from pydantic import dataclasses
from sqlalchemy import Connection
from sqlmodel import Session


@dataclasses.dataclass
class Credentials:
    """DB credentials."""

    user: str | None
    password: str | None
    host: str
    port: str
    db_name: str
    role: str | None = None

    def get_connection_string(self) -> str:
        """Get connection string for DB."""
        return get_connection_string(
            self.user,
            self.host,
            self.port,
            self.password,
            self.db_name,
            self.role,
        )


def get_connection_string(  # noqa: PLR0913
    user: str | None,
    host: str,
    port: str,
    password: str | None,
    db_name: str,
    role: str | None = None,
) -> str:
    """Get connection string for DB; empty user and password are omitted."""
    url = sqlalchemy.engine.URL.create(
        "postgresql+psycopg",
        username=user or None,
        password=password or None,
        host=host,
        port=int(port),
        database=db_name,
    )
    connection_string = url.render_as_string(hide_password=False)
    if role:
        connection_string += f"?options=-crole={role}"
    return connection_string


@contextmanager
def get_session(credentials: Credentials) -> Generator[Session, Any, None]:
    """Get SQLModel Session."""
    engine = sqlalchemy.create_engine(credentials.get_connection_string())
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


@contextmanager
def get_autocommit_connection(
    credentials: Credentials,
) -> Generator[Connection, Any, None]:
    """Get sqlalchemy Connection with autocommit isolation level."""
    engine = sqlalchemy.create_engine(credentials.get_connection_string())
    try:
        connection = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
        try:
            yield connection
        finally:
            connection.close()
    finally:
        engine.dispose()
