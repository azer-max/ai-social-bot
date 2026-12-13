"""job image_mode (per-job fast / batch / original) and publication kind (video / photos)

Revision ID: c9e5a3f1d7b2
Revises: b4d8f2a6c1e3
Create Date: 2026-10-07 21:45:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c9e5a3f1d7b2"
down_revision: str | None = "b4d8f2a6c1e3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("image_mode", sa.String(length=16), nullable=True))
    op.add_column("publications", sa.Column("kind", sa.String(length=16), nullable=False, server_default="video"))


def downgrade() -> None:
    op.drop_column("publications", "kind")
    op.drop_column("jobs", "image_mode")
