"""Experiment management endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cavendish.database import get_db
from cavendish.models import Experiment, GitCredential, Registry, RegistryExperiment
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
    repo_url: str
    branch: str
    git_credential_id: str | None
    registry_experiment_id: str | None = None
    subdirectory: str | None = None
    fallback_name: str | None = None

    if data.identifier:
        identifier = data.identifier.strip()
        if "/" in identifier:
            registry_name, experiment_name = identifier.split("/", 1)
            resolved = await db.execute(
                select(Registry, RegistryExperiment)
                .join(RegistryExperiment, RegistryExperiment.registry_id == Registry.id)
                .where(Registry.name == registry_name)
                .where(RegistryExperiment.name == experiment_name)
            )
            row = resolved.first()
            if not row:
                raise HTTPException(status_code=404, detail="Registry experiment not found")
            registry, reg_exp = row
        else:
            resolved = await db.execute(
                select(Registry, RegistryExperiment)
                .join(RegistryExperiment, RegistryExperiment.registry_id == Registry.id)
                .where(RegistryExperiment.name == identifier)
            )
            rows = resolved.all()
            if not rows:
                raise HTTPException(status_code=404, detail="Registry experiment not found")
            if len(rows) > 1:
                candidates = [f"{r.name}/{e.name}" for r, e in rows]
                raise HTTPException(status_code=409, detail={"candidates": candidates})
            registry, reg_exp = rows[0]

        repo_url = reg_exp.url
        branch = registry.branch
        git_credential_id = registry.git_credential_id
        registry_experiment_id = reg_exp.id
        subdirectory = reg_exp.subdirectory
        fallback_name = reg_exp.name
    else:
        repo_url = str(data.repo_url)
        branch = data.branch
        git_credential_id = data.git_credential_id

    if git_credential_id:
        result = await db.execute(
            select(GitCredential).where(GitCredential.id == git_credential_id)
        )
        credential = result.scalar_one_or_none()
        if not credential:
            raise HTTPException(status_code=404, detail="Git credential not found")
        token = decrypt_secret(credential.token_encrypted)

    # Clone/update repository and extract metadata
    try:
        repo_info = await git_service.clone_or_update(
            repo_url,
            branch,
            subdirectory=subdirectory,
            token=token,
            read_experiment_metadata=True,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    experiment = Experiment(
        name=repo_info.get("name") or fallback_name or repo_url,
        repo_url=repo_url,
        branch=branch,
        subdirectory=subdirectory,
        git_credential_id=git_credential_id,
        registry_experiment_id=registry_experiment_id,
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

    try:
        repo_info = await git_service.clone_or_update(
            experiment.repo_url,
            experiment.branch,
            subdirectory=experiment.subdirectory,
            token=token,
            read_experiment_metadata=True,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    experiment.cache_path = repo_info["cache_path"]
    experiment.parameter_schema = repo_info.get("parameter_schema")
    await db.commit()
    await db.refresh(experiment)
    return experiment
