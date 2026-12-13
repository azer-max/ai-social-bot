"""job ai_batch: pending Gemini Batch API job for image editing

Revision ID: b4d8f2a6c1e3
Revises: a7c3e1d9b2f4
Create Date: 2026-10-07 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b4d8f2a6c1e3"
down_revision: str | None = "a7c3e1d9b2f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("ai_batch", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "ai_batch")
