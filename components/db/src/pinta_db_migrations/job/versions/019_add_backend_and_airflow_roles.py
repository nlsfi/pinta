# Copyright (c) 2026 National Land Survey of Finland
# (https://www.maanmittauslaitos.fi/en).
# This file is part of the Pinta.
# Licensed under the MIT License; see the repository LICENSE file.

"""Add backend and airflow roles

Revision ID: 019
Revises: 018
Create Date: 2026-12-03 08:45:00.000000

"""

import os
from collections.abc import Sequence

from pinta_db_migrations import _schema_op as schema_op

# revision identifiers, used by Alembic.
revision: str = "019"
down_revision: str | Sequence[str] | None = "018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BACKEND = os.environ["DB_JOB_BACKEND_ROLE"]
AIRFLOW = os.environ["DB_JOB_AIRFLOW_ROLE"]


def upgrade() -> None:
    """Upgrade schema."""
    # The backend role may already exist, e.g. when it is shared with the
    # primary database cluster; creation skips existing roles.
    schema_op.create_role_if_not_exists(BACKEND)
    schema_op.create_role_if_not_exists(AIRFLOW)


def downgrade() -> None:
    """Downgrade schema."""
    schema_op.drop_role(AIRFLOW)
    # Backend role is not dropped, it may be used by the primary database
