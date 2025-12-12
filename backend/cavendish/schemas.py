"""Pydantic schemas for API request/response models."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, HttpUrl
from pydantic import model_validator

from cavendish.models import RunStatus

# --- Experiment Schemas ---


class ExperimentCreate(BaseModel):
    """Schema for creating an experiment."""

    repo_url: HttpUrl | None = None
    identifier: str | None = None
    branch: str = "main"
    git_credential_id: str | None = None

    @model_validator(mode="after")
    def validate_one_of_repo_url_or_identifier(self) -> "ExperimentCreate":
        if bool(self.repo_url) == bool(self.identifier):
            raise ValueError("Provide exactly one of repo_url or identifier")
        return self


class ExperimentResponse(BaseModel):
    """Schema for experiment response."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    repo_url: str
    branch: str
    subdirectory: str | None = None
    git_credential_id: str | None
    registry_experiment_id: str | None = None
    cache_path: str | None
    parameter_schema: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class ExperimentListResponse(BaseModel):
    """Schema for list of experiments."""

    experiments: list[ExperimentResponse]


# --- Git Credential Schemas ---


class GitCredentialCreate(BaseModel):
    """Schema for creating a git credential."""

    name: str
    token: str
    provider: str = "github"


class GitCredentialResponse(BaseModel):
    """Schema for git credential response (token is never returned)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    provider: str
    created_at: datetime
    updated_at: datetime


class GitCredentialListResponse(BaseModel):
    """Schema for list of git credentials."""

    credentials: list[GitCredentialResponse]


# --- Run Schemas ---


class RunCreate(BaseModel):
    """Schema for creating a run."""

    experiment_id: str
    parameters: dict[str, Any] | None = None


class RunResponse(BaseModel):
    """Schema for run response."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    experiment_id: str
    parameters: dict[str, Any] | None
    status: RunStatus
    container_id: str | None
    output_path: str | None
    started_at: datetime | None
    finished_at: datetime | None
    error_message: str | None


class RunListResponse(BaseModel):
    """Schema for list of runs."""

    runs: list[RunResponse]


# --- Results Schemas ---


class ResultFile(BaseModel):
    """Schema for a result file."""

    name: str
    path: str
    size: int
    is_directory: bool


class ResultsListResponse(BaseModel):
    """Schema for list of result files."""

    files: list[ResultFile]


# --- Registry Schemas ---


class RegistryCreate(BaseModel):
    """Schema for adding a registry."""

    repo_url: HttpUrl
    branch: str = "main"
    git_credential_id: str | None = None


class RegistryResponse(BaseModel):
    """Schema for registry response."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    repo_url: str
    branch: str
    git_credential_id: str | None
    cache_path: str | None
    experiment_count: int = 0
    created_at: datetime
    updated_at: datetime


class RegistryListResponse(BaseModel):
    """Schema for list of registries."""

    registries: list[RegistryResponse]
