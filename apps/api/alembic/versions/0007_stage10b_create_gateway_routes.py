"""create gateway routes

Revision ID: 0007_stage10b
Revises: 0006_stage8
Create Date: 2026-05-26 21:15:00
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "0007_stage10b"
down_revision = "0006_stage8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "gateway_routes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("deployment_id", sa.Uuid(), nullable=False),
        sa.Column("node_id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("route_slug", sa.String(length=64), nullable=False),
        sa.Column("public_path", sa.String(length=255), nullable=False),
        sa.Column("local_url", sa.Text(), nullable=False),
        sa.Column("upstream_url", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=100), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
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
        sa.Column("last_applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("disabled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["deployment_id"], ["deployments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["node_id"], ["nodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agent_id"], ["agents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_gateway_routes_deployment_id", "gateway_routes", ["deployment_id"])
    op.create_index("ix_gateway_routes_agent_id", "gateway_routes", ["agent_id"])
    op.create_index("ix_gateway_routes_node_id", "gateway_routes", ["node_id"])
    op.create_index("ix_gateway_routes_status", "gateway_routes", ["status"])
    op.create_index(
        "ix_gateway_routes_route_slug_pending_active_unique",
        "gateway_routes",
        ["route_slug"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'active')"),
    )


def downgrade() -> None:
    op.drop_index("ix_gateway_routes_route_slug_pending_active_unique", table_name="gateway_routes")
    op.drop_index("ix_gateway_routes_status", table_name="gateway_routes")
    op.drop_index("ix_gateway_routes_node_id", table_name="gateway_routes")
    op.drop_index("ix_gateway_routes_agent_id", table_name="gateway_routes")
    op.drop_index("ix_gateway_routes_deployment_id", table_name="gateway_routes")
    op.drop_table("gateway_routes")
