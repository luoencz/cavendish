"""Experiment management endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cavendish.database import get_db
from cavendish.models import Experiment, GitCredential
from cavendish.schemas import ExperimentCreate, ExperimentListResponse, ExperimentResponse
from cavendish.services.crypto import decrypt_secret
from cavendish.services.git import GitService

router = APIRouter()


@router.get("", response_model=ExperimentListResponse)
async def list_experiments(db: Annotated[AsyncSession, Depends(get_db)]) -> ExperimentListResponse:
    """List all registered experiments."""
    result = await db.execute(select(Experiment).order_by(Experiment.created_at.desc()))
    experiments = result.scalars().all()
    return ExperimentListResponse(experiments=list(experiments))


@router.post("", response_model=ExperimentResponse, status_code=201)
async def create_experiment(
    data: ExperimentCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Experiment:
    """Register a new experiment from a GitHub repository."""
    git_service = GitService()

    token: str | None = None
    if data.git_credential_id:
        result = await db.execute(
            select(GitCredential).where(GitCredential.id == data.git_credential_id)
        )
        credential = result.scalar_one_or_none()
        if not credential:
            raise HTTPException(status_code=404, detail="Git credential not found")
        token = decrypt_secret(credential.token_encrypted)

    # Clone/update repository and extract metadata
    repo_info = await git_service.clone_or_update(str(data.repo_url), data.branch, token=token)

    experiment = Experiment(
        name=repo_info["name"],
        repo_url=str(data.repo_url),
        branch=data.branch,
        git_credential_id=data.git_credential_id,
        cache_path=repo_info["cache_path"],
        parameter_schema=repo_info.get("parameter_schema"),
    )
    db.add(experiment)
    await db.commit()
    await db.refresh(experiment)
    return experiment


@router.get("/{experiment_id}", response_model=ExperimentResponse)
async def get_experiment(
    experiment_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Experiment:
    """Get experiment details by ID."""
    result = await db.execute(select(Experiment).where(Experiment.id == experiment_id))
    experiment = result.scalar_one_or_none()
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")
    return experiment


@router.delete("/{experiment_id}", status_code=204)
async def delete_experiment(
    experiment_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Unregister an experiment."""
    result = await db.execute(select(Experiment).where(Experiment.id == experiment_id))
    experiment = result.scalar_one_or_none()
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")
    await db.delete(experiment)
    await db.commit()


@router.post("/{experiment_id}/sync", response_model=ExperimentResponse)
async def sync_experiment(
    experiment_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Experiment:
    """Pull latest changes from git repository."""
    result = await db.execute(select(Experiment).where(Experiment.id == experiment_id))
    experiment = result.scalar_one_or_none()
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")

    git_service = GitService()
    token: str | None = None
    if experiment.git_credential_id:
        result = await db.execute(
            select(GitCredential).where(GitCredential.id == experiment.git_credential_id)
        )
        credential = result.scalar_one_or_none()
        if not credential:
            raise HTTPException(status_code=404, detail="Git credential not found")
        token = decrypt_secret(credential.token_encrypted)

    repo_info = await git_service.clone_or_update(
        experiment.repo_url,
        experiment.branch,
        token=token,
    )

    experiment.cache_path = repo_info["cache_path"]
    experiment.parameter_schema = repo_info.get("parameter_schema")
    await db.commit()
    await db.refresh(experiment)
    return experiment
