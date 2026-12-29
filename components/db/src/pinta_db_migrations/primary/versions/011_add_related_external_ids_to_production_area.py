# Copyright (c) 2026 National Land Survey of Finland
# (https://www.maanmittauslaitos.fi/en).
# This file is part of the Pinta.
# Licensed under the MIT License; see the repository LICENSE file.

"""Add related external ids to production area

Revision ID: 011
Revises: 010
Create Date: 2026-12-29

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "011"
down_revision: str | Sequence[str] | None = "010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "production_area",
        sa.Column(
            "related_external_ids",
            postgresql.ARRAY(sa.BigInteger()),
            nullable=True,
        ),
        schema="management",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("production_area", "related_external_ids", schema="management")
