"""add job correlation id

Revision ID: 0013_stage15c
Revises: 0012_stage15b
Create Date: 2026-06-09 18:30:00
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0013_stage15c"
down_revision = "0012_stage15b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("correlation_id", sa.String(length=128), nullable=True))
    op.create_index("ix_jobs_correlation_id", "jobs", ["correlation_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_jobs_correlation_id", table_name="jobs")
    op.drop_column("jobs", "correlation_id")
