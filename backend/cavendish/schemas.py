"""Pydantic schemas for API request/response models."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, HttpUrl

from cavendish.models import RunStatus

# --- Experiment Schemas ---


class ExperimentCreate(BaseModel):
    """Schema for creating an experiment."""

    repo_url: HttpUrl
    branch: str = "main"
    git_credential_id: str | None = None


class ExperimentResponse(BaseModel):
    """Schema for experiment response."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    repo_url: str
    branch: str
    git_credential_id: str | None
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
