"""Registry management endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cavendish.database import get_db
from cavendish.models import Experiment, GitCredential, Registry, RegistryExperiment
from cavendish.schemas import (
    RegistryCreate,
    RegistryListResponse,
    RegistryResponse,
)
from cavendish.services.crypto import decrypt_secret
from cavendish.services.git import GitService
from cavendish.services.registry import parse_registry_yaml

router = APIRouter()


@router.get("", response_model=RegistryListResponse)
async def list_registries(db: Annotated[AsyncSession, Depends(get_db)]) -> RegistryListResponse:
    """List registries with experiment counts."""
    counts_subq = (
        select(
            RegistryExperiment.registry_id.label("registry_id"),
            func.count(RegistryExperiment.id).label("experiment_count"),
        )
        .group_by(RegistryExperiment.registry_id)
        .subquery()
    )

    rows = await db.execute(
        select(
            Registry,
            func.coalesce(counts_subq.c.experiment_count, 0).label("experiment_count"),
        )
        .outerjoin(counts_subq, counts_subq.c.registry_id == Registry.id)
        .order_by(Registry.created_at.desc())
    )

    registries: list[RegistryResponse] = []
    for registry, experiment_count in rows.all():
        registries.append(
            RegistryResponse.model_validate(registry).model_copy(
                update={"experiment_count": int(experiment_count)}
            )
        )

    return RegistryListResponse(registries=registries)


@router.post("", response_model=RegistryResponse, status_code=201)
async def add_registry(
    data: RegistryCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RegistryResponse:
    """Add a registry by cloning repo and persisting parsed entries."""
    token: str | None = None
    if data.git_credential_id:
        result = await db.execute(
            select(GitCredential).where(GitCredential.id == data.git_credential_id)
        )
        credential = result.scalar_one_or_none()
        if not credential:
            raise HTTPException(status_code=404, detail="Git credential not found")
        token = decrypt_secret(credential.token_encrypted)

    git_service = GitService()
    repo_info = await git_service.clone_or_update(str(data.repo_url), data.branch, token=token)
    repo_path = Path(repo_info["cache_path"])

    registry_file = repo_path / "cavendish-registry.yaml"
    if not registry_file.exists():
        raise HTTPException(
            status_code=400,
            detail="Missing cavendish-registry.yaml in registry repo",
        )

    try:
        parsed = parse_registry_yaml(registry_file)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    existing = await db.execute(select(Registry).where(Registry.name == parsed.name))
    registry = existing.scalar_one_or_none()

    if registry and registry.repo_url != str(data.repo_url):
        raise HTTPException(
            status_code=409,
            detail="Registry name already exists with a different repo_url",
        )

    if not registry:
        registry = Registry(
            name=parsed.name,
            repo_url=str(data.repo_url),
            branch=data.branch,
            git_credential_id=data.git_credential_id,
            cache_path=str(repo_path),
        )
        db.add(registry)
        await db.flush()
    else:
        registry.repo_url = str(data.repo_url)
        registry.branch = data.branch
        registry.git_credential_id = data.git_credential_id
        registry.cache_path = str(repo_path)

    await db.execute(
        delete(RegistryExperiment).where(RegistryExperiment.registry_id == registry.id)
    )
    db.add_all(
        [
            RegistryExperiment(
                registry_id=registry.id,
                name=e.name,
                url=e.url,
                subdirectory=e.subdirectory,
            )
            for e in parsed.experiments
        ]
    )

    await db.commit()
    await db.refresh(registry)

    # experiment_count is derived; compute cheaply
    count_result = await db.execute(
        select(func.count(RegistryExperiment.id)).where(
            RegistryExperiment.registry_id == registry.id
        )
    )
    experiment_count = int(count_result.scalar_one())
    return RegistryResponse.model_validate(registry).model_copy(
        update={"experiment_count": experiment_count}
    )


@router.post("/{registry_id}/sync", response_model=RegistryResponse)
async def sync_registry(
    registry_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RegistryResponse:
    """Pull latest changes from the registry repo and refresh DB entries."""
    result = await db.execute(select(Registry).where(Registry.id == registry_id))
    registry = result.scalar_one_or_none()
    if not registry:
        raise HTTPException(status_code=404, detail="Registry not found")

    token: str | None = None
    if registry.git_credential_id:
        result = await db.execute(
            select(GitCredential).where(GitCredential.id == registry.git_credential_id)
        )
        credential = result.scalar_one_or_none()
        if not credential:
            raise HTTPException(status_code=404, detail="Git credential not found")
        token = decrypt_secret(credential.token_encrypted)

    git_service = GitService()
    repo_info = await git_service.clone_or_update(registry.repo_url, registry.branch, token=token)
    repo_path = Path(repo_info["cache_path"])
    registry_file = repo_path / "cavendish-registry.yaml"
    if not registry_file.exists():
        raise HTTPException(
            status_code=400,
            detail="Missing cavendish-registry.yaml in registry repo",
        )

    try:
        parsed = parse_registry_yaml(registry_file)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    if parsed.name != registry.name:
        raise HTTPException(
            status_code=409,
            detail="Registry name in cavendish-registry.yaml does not match existing registry name",
        )

    registry.cache_path = str(repo_path)

    await db.execute(
        delete(RegistryExperiment).where(RegistryExperiment.registry_id == registry.id)
    )
    db.add_all(
        [
            RegistryExperiment(
                registry_id=registry.id,
                name=e.name,
                url=e.url,
                subdirectory=e.subdirectory,
            )
            for e in parsed.experiments
        ]
    )

    await db.commit()
    await db.refresh(registry)

    count_result = await db.execute(
        select(func.count(RegistryExperiment.id)).where(
            RegistryExperiment.registry_id == registry.id
        )
    )
    experiment_count = int(count_result.scalar_one())
    return RegistryResponse.model_validate(registry).model_copy(
        update={"experiment_count": experiment_count}
    )


@router.delete("/{registry_id}", status_code=204)
async def delete_registry(
    registry_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Delete a registry if none of its entries are referenced by experiments."""
    result = await db.execute(select(Registry).where(Registry.id == registry_id))
    registry = result.scalar_one_or_none()
    if not registry:
        raise HTTPException(status_code=404, detail="Registry not found")

    used = await db.execute(
        select(Experiment.id)
        .join(RegistryExperiment, Experiment.registry_experiment_id == RegistryExperiment.id)
        .where(RegistryExperiment.registry_id == registry_id)
        .limit(1)
    )
    if used.first():
        raise HTTPException(status_code=409, detail="Registry is referenced by experiments")

    await db.delete(registry)
    await db.commit()


