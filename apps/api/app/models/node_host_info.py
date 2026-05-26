from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BIGINT, JSON, Boolean, DateTime, ForeignKey, Integer, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class NodeHostInfo(Base):
    __tablename__ = "node_host_info"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    node_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("nodes.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    host_display_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    environment_hostname: Mapped[str | None] = mapped_column(String(255), nullable=True)
    container_hostname: Mapped[str | None] = mapped_column(String(255), nullable=True)
    os_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    os_version: Mapped[str | None] = mapped_column(String(255), nullable=True)
    kernel_version: Mapped[str | None] = mapped_column(String(255), nullable=True)
    architecture: Mapped[str | None] = mapped_column(String(255), nullable=True)
    machine: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cpu_model: Mapped[str | None] = mapped_column(String(255), nullable=True)
    cpu_physical_cores: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cpu_logical_cores: Mapped[int | None] = mapped_column(Integer, nullable=True)
    memory_total_bytes: Mapped[int | None] = mapped_column(BIGINT, nullable=True)
    environment_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_containerized: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    runtime: Mapped[str | None] = mapped_column(String(100), nullable=True)
    docker_available: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    docker_version: Mapped[str | None] = mapped_column(String(255), nullable=True)
    compose_available: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    compose_version: Mapped[str | None] = mapped_column(String(255), nullable=True)
    can_manage_forgebox_deployments: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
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

    node = relationship("Node", back_populates="host_info")
