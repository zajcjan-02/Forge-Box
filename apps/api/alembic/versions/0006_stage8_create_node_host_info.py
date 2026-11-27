"""create node host info

Revision ID: 0006_stage8
Revises: 0005_stage5b
Create Date: 2026-05-24 12:00:00
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0006_stage8"
down_revision = "0005_stage5b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "node_host_info",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("node_id", sa.Uuid(), nullable=False),
        sa.Column("host_display_name", sa.String(length=255), nullable=True),
        sa.Column("environment_hostname", sa.String(length=255), nullable=True),
        sa.Column("container_hostname", sa.String(length=255), nullable=True),
        sa.Column("os_name", sa.String(length=255), nullable=True),
        sa.Column("os_version", sa.String(length=255), nullable=True),
        sa.Column("kernel_version", sa.String(length=255), nullable=True),
        sa.Column("architecture", sa.String(length=255), nullable=True),
        sa.Column("machine", sa.String(length=255), nullable=True),
        sa.Column("cpu_model", sa.String(length=255), nullable=True),
        sa.Column("cpu_physical_cores", sa.Integer(), nullable=True),
        sa.Column("cpu_logical_cores", sa.Integer(), nullable=True),
        sa.Column("memory_total_bytes", sa.BigInteger(), nullable=True),
        sa.Column("environment_type", sa.String(length=100), nullable=True),
        sa.Column("is_containerized", sa.Boolean(), nullable=True),
        sa.Column("runtime", sa.String(length=100), nullable=True),
        sa.Column("docker_available", sa.Boolean(), nullable=True),
        sa.Column("docker_version", sa.String(length=255), nullable=True),
        sa.Column("compose_available", sa.Boolean(), nullable=True),
        sa.Column("compose_version", sa.String(length=255), nullable=True),
        sa.Column("can_manage_forgebox_deployments", sa.Boolean(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.ForeignKeyConstraint(["node_id"], ["nodes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("node_id"),
    )
    op.create_index("ix_node_host_info_collected_at", "node_host_info", ["collected_at"])


def downgrade() -> None:
    op.drop_index("ix_node_host_info_collected_at", table_name="node_host_info")
    op.drop_table("node_host_info")
