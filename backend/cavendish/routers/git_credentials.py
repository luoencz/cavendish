"""Git credential management endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cavendish.database import get_db
from cavendish.models import Experiment, GitCredential, Registry
from cavendish.schemas import (
    GitCredentialCreate,
    GitCredentialListResponse,
    GitCredentialResponse,
)
from cavendish.services.crypto import encrypt_secret

router = APIRouter()


@router.get("", response_model=GitCredentialListResponse)
async def list_git_credentials(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GitCredentialListResponse:
    """List all stored git credentials (never returns token)."""
    result = await db.execute(select(GitCredential).order_by(GitCredential.created_at.desc()))
    credentials = result.scalars().all()
    return GitCredentialListResponse(credentials=list(credentials))


@router.post("", response_model=GitCredentialResponse, status_code=201)
async def create_git_credential(
    data: GitCredentialCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GitCredential:
    """Create a git credential (token is encrypted at rest)."""
    token_encrypted = encrypt_secret(data.token)

    credential = GitCredential(
        name=data.name,
        provider=data.provider,
        token_encrypted=token_encrypted,
    )
    db.add(credential)
    await db.commit()
    await db.refresh(credential)

    return credential


@router.delete("/{credential_id}", status_code=204)
async def delete_git_credential(
    credential_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    """Delete a git credential if it is not referenced by experiments."""
    result = await db.execute(select(GitCredential).where(GitCredential.id == credential_id))
    credential = result.scalar_one_or_none()
    if not credential:
        raise HTTPException(status_code=404, detail="Credential not found")

    used = await db.execute(
        select(Experiment.id).where(Experiment.git_credential_id == credential_id).limit(1)
    )
    if used.first():
        raise HTTPException(status_code=409, detail="Credential is referenced by experiments")

    used = await db.execute(
        select(Registry.id).where(Registry.git_credential_id == credential_id).limit(1)
    )
    if used.first():
        raise HTTPException(status_code=409, detail="Credential is referenced by registries")

    await db.delete(credential)
    await db.commit()


