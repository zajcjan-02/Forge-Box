from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Deployment(Base):
    __tablename__ = "deployments"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    node_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("nodes.id", ondelete="CASCADE"),
        nullable=False,
    )
    agent_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("agents.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    runtime: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(100), nullable=False)
    runtime_deployment_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    working_directory: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    agent = relationship("Agent", back_populates="deployments")
    node = relationship("Node", back_populates="deployments")
    backup_policies = relationship(
        "BackupPolicy",
        back_populates="deployment",
        cascade="all, delete-orphan",
    )
    backup_runs = relationship(
        "BackupRun",
        back_populates="deployment",
        cascade="all, delete-orphan",
    )
    restore_source_runs = relationship(
        "RestoreRun",
        foreign_keys="RestoreRun.source_deployment_id",
        back_populates="source_deployment",
    )
    restore_target_runs = relationship(
        "RestoreRun",
        foreign_keys="RestoreRun.target_deployment_id",
        back_populates="target_deployment",
    )
    events = relationship(
        "DeploymentEvent",
        back_populates="deployment",
        cascade="all, delete-orphan",
    )
    gateway_routes = relationship(
        "GatewayRoute",
        back_populates="deployment",
        cascade="all, delete-orphan",
    )
    jobs = relationship("Job", back_populates="deployment")
