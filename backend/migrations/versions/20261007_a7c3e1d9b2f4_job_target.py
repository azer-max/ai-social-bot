"""job target: images | video | publish

Revision ID: a7c3e1d9b2f4
Revises: f0255932f813
Create Date: 2026-10-07 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7c3e1d9b2f4"
down_revision: str | None = "f0255932f813"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("target", sa.String(length=16), nullable=False, server_default="video"))


def downgrade() -> None:
    op.drop_column("jobs", "target")
