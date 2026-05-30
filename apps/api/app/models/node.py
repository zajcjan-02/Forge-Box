from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Node(Base):
    __tablename__ = "nodes"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    hostname: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(100), nullable=False)
    runtime: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_local: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    os_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    os_version: Mapped[str | None] = mapped_column(String(255), nullable=True)
    architecture: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cpu_model: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cpu_cores: Mapped[int | None] = mapped_column(Integer, nullable=True)
    memory_total_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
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

    metric_snapshots = relationship(
        "NodeMetricSnapshot",
        back_populates="node",
        cascade="all, delete-orphan",
    )
    agents = relationship(
        "Agent",
        back_populates="node",
        cascade="all, delete-orphan",
    )
    backup_policies = relationship(
        "BackupPolicy",
        back_populates="node",
        cascade="all, delete-orphan",
    )
    backup_runs = relationship(
        "BackupRun",
        back_populates="node",
        cascade="all, delete-orphan",
    )
    restore_runs = relationship(
        "RestoreRun",
        back_populates="target_node",
        cascade="all, delete-orphan",
    )
    deployments = relationship(
        "Deployment",
        back_populates="node",
        cascade="all, delete-orphan",
    )
    gateway_routes = relationship(
        "GatewayRoute",
        back_populates="node",
        cascade="all, delete-orphan",
    )
    jobs = relationship(
        "Job",
        back_populates="node",
        cascade="all, delete-orphan",
    )
    host_info = relationship(
        "NodeHostInfo",
        back_populates="node",
        cascade="all, delete-orphan",
        uselist=False,
    )
