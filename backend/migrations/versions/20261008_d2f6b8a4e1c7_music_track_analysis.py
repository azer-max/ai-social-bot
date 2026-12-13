"""music track listening notes (analysis JSON, analyzed_at, analysis_error)

Revision ID: d2f6b8a4e1c7
Revises: c9e5a3f1d7b2
Create Date: 2026-10-08 00:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d2f6b8a4e1c7"
down_revision: str | None = "c9e5a3f1d7b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("music_tracks", sa.Column("analysis", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"), nullable=True))
    op.add_column("music_tracks", sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("music_tracks", sa.Column("analysis_error", sa.String(length=500), nullable=True))


def downgrade() -> None:
    op.drop_column("music_tracks", "analysis_error")
    op.drop_column("music_tracks", "analyzed_at")
    op.drop_column("music_tracks", "analysis")
