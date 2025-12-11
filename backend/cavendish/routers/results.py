"""Results retrieval endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cavendish.database import get_db
from cavendish.models import Run
from cavendish.schemas import ResultsListResponse
from cavendish.services.storage import StorageService

router = APIRouter()


@router.get("/{run_id}", response_model=ResultsListResponse)
async def list_results(
    run_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ResultsListResponse:
    """List result files for a run."""
    result = await db.execute(select(Run).where(Run.id == run_id))
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    if not run.output_path:
        return ResultsListResponse(files=[])

    storage = StorageService()
    files = await storage.list_files(run.output_path)
    return ResultsListResponse(files=files)


@router.get("/{run_id}/{path:path}")
async def get_result_file(
    run_id: str,
    path: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> FileResponse:
    """Download a specific result file."""
    result = await db.execute(select(Run).where(Run.id == run_id))
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    if not run.output_path:
        raise HTTPException(status_code=404, detail="No results available for this run")

    storage = StorageService()
    file_path = await storage.get_file_path(run.output_path, path)

    if not file_path:
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(file_path)
