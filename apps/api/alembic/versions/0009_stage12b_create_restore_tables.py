"""create restore tables

Revision ID: 0009_stage12b
Revises: 0008_stage11b
Create Date: 2026-05-30 17:25:00
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0009_stage12b"
down_revision = "0008_stage11b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "restore_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("backup_run_id", sa.Uuid(), nullable=False),
        sa.Column("source_deployment_id", sa.Uuid(), nullable=False),
        sa.Column("target_deployment_id", sa.Uuid(), nullable=True),
        sa.Column("target_agent_id", sa.Uuid(), nullable=False),
        sa.Column("target_node_id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=True),
        sa.Column("mode", sa.String(length=100), nullable=False),
        sa.Column("new_deployment_name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=100), nullable=False),
        sa.Column("artifact_name", sa.String(length=255), nullable=False),
        sa.Column("artifact_path", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["backup_run_id"], ["backup_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_deployment_id"], ["deployments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_deployment_id"], ["deployments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["target_agent_id"], ["agents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_node_id"], ["nodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id"),
    )
    op.create_index("ix_restore_runs_backup_run_id", "restore_runs", ["backup_run_id"])
    op.create_index("ix_restore_runs_source_deployment_id", "restore_runs", ["source_deployment_id"])
    op.create_index("ix_restore_runs_target_deployment_id", "restore_runs", ["target_deployment_id"])
    op.create_index("ix_restore_runs_target_agent_id", "restore_runs", ["target_agent_id"])
    op.create_index("ix_restore_runs_target_node_id", "restore_runs", ["target_node_id"])
    op.create_index("ix_restore_runs_status", "restore_runs", ["status"])

    op.create_table(
        "restore_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("restore_run_id", sa.Uuid(), nullable=False),
        sa.Column("level", sa.String(length=20), nullable=False),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["restore_run_id"], ["restore_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_restore_events_restore_run_id", "restore_events", ["restore_run_id"])


def downgrade() -> None:
    op.drop_index("ix_restore_events_restore_run_id", table_name="restore_events")
    op.drop_table("restore_events")
    op.drop_index("ix_restore_runs_status", table_name="restore_runs")
    op.drop_index("ix_restore_runs_target_node_id", table_name="restore_runs")
    op.drop_index("ix_restore_runs_target_agent_id", table_name="restore_runs")
    op.drop_index("ix_restore_runs_target_deployment_id", table_name="restore_runs")
    op.drop_index("ix_restore_runs_source_deployment_id", table_name="restore_runs")
    op.drop_index("ix_restore_runs_backup_run_id", table_name="restore_runs")
    op.drop_table("restore_runs")
