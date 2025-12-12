"""SQLAlchemy database models."""

import enum
from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from cavendish.database import Base


def generate_uuid() -> str:
    """Generate a UUID string."""
    return str(uuid4())


class RunStatus(str, enum.Enum):
    """Status of an experiment run."""

    PENDING = "pending"
    BUILDING = "building"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Registry(Base):
    """An experiment registry from a git repository."""

    __tablename__ = "registries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    repo_url: Mapped[str] = mapped_column(String(500), nullable=False)
    branch: Mapped[str] = mapped_column(String(100), default="main")
    git_credential_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("git_credentials.id"), nullable=True
    )
    cache_path: Mapped[str] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    experiments: Mapped[list["RegistryExperiment"]] = relationship(
        "RegistryExperiment", back_populates="registry", cascade="all, delete-orphan"
    )
    git_credential: Mapped["GitCredential | None"] = relationship(
        "GitCredential", back_populates="registries"
    )


class RegistryExperiment(Base):
    """An experiment entry within a registry."""

    __tablename__ = "registry_experiments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    registry_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("registries.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    subdirectory: Mapped[str | None] = mapped_column(String(500), nullable=True)

    registry: Mapped["Registry"] = relationship("Registry", back_populates="experiments")
    derived_experiments: Mapped[list["Experiment"]] = relationship(
        "Experiment", back_populates="registry_experiment"
    )

    __table_args__ = (
        UniqueConstraint("registry_id", "name", name="uq_registry_experiment_name"),
    )


class Experiment(Base):
    """An experiment registered from a git repository."""

    __tablename__ = "experiments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    repo_url: Mapped[str] = mapped_column(String(500), nullable=False)
    branch: Mapped[str] = mapped_column(String(100), default="main")
    subdirectory: Mapped[str | None] = mapped_column(String(500), nullable=True)
    git_credential_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("git_credentials.id"), nullable=True
    )
    registry_experiment_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("registry_experiments.id"), nullable=True
    )
    cache_path: Mapped[str] = mapped_column(String(500), nullable=True)
    parameter_schema: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    runs: Mapped[list["Run"]] = relationship("Run", back_populates="experiment")
    git_credential: Mapped["GitCredential | None"] = relationship(
        "GitCredential", back_populates="experiments"
    )
    registry_experiment: Mapped["RegistryExperiment | None"] = relationship(
        "RegistryExperiment", back_populates="derived_experiments"
    )


class GitCredential(Base):
    """A persisted git credential (e.g. GitHub PAT), encrypted at rest."""

    __tablename__ = "git_credentials"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    provider: Mapped[str] = mapped_column(String(50), default="github", nullable=False)
    token_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    experiments: Mapped[list["Experiment"]] = relationship(
        "Experiment", back_populates="git_credential"
    )
    registries: Mapped[list["Registry"]] = relationship(
        "Registry", back_populates="git_credential"
    )


class Run(Base):
    """A single run of an experiment."""

    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    experiment_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("experiments.id"), nullable=False
    )
    parameters: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[RunStatus] = mapped_column(
        Enum(RunStatus), default=RunStatus.PENDING, nullable=False
    )
    container_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    output_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    experiment: Mapped["Experiment"] = relationship("Experiment", back_populates="runs")
