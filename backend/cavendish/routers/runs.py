"""Run management endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from cavendish.database import get_db
from cavendish.models import Experiment, Run, RunStatus
from cavendish.schemas import RunCreate, RunListResponse, RunResponse
from cavendish.services.orchestrator import Orchestrator

router = APIRouter()


@router.get("", response_model=RunListResponse)
async def list_runs(
    db: Annotated[AsyncSession, Depends(get_db)],
    experiment_id: str | None = None,
    status: RunStatus | None = None,
) -> RunListResponse:
    """List runs with optional filters."""
    query = select(Run).order_by(Run.started_at.desc())

    if experiment_id:
        query = query.where(Run.experiment_id == experiment_id)
    if status:
        query = query.where(Run.status == status)

    result = await db.execute(query)
    runs = result.scalars().all()
    return RunListResponse(runs=list(runs))


@router.post("", response_model=RunResponse, status_code=201)
async def create_run(
    data: RunCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Run:
    """Start a new experiment run."""
    # Verify experiment exists
    result = await db.execute(select(Experiment).where(Experiment.id == data.experiment_id))
    experiment = result.scalar_one_or_none()
    if not experiment:
        raise HTTPException(status_code=404, detail="Experiment not found")

    # Create run record
    run = Run(
        experiment_id=data.experiment_id,
        parameters=data.parameters,
        status=RunStatus.PENDING,
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    # Start the run in background
    orchestrator = Orchestrator()
    await orchestrator.start_run(run.id)

    await db.refresh(run)
    return run


@router.get("/{run_id}", response_model=RunResponse)
async def get_run(
    run_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Run:
    """Get run details by ID."""
    result = await db.execute(select(Run).where(Run.id == run_id))
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@router.post("/{run_id}/cancel", response_model=RunResponse)
async def cancel_run(
    run_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Run:
    """Cancel a running experiment."""
    result = await db.execute(select(Run).where(Run.id == run_id))
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    if run.status not in (RunStatus.PENDING, RunStatus.BUILDING, RunStatus.RUNNING):
        raise HTTPException(status_code=400, detail="Run cannot be cancelled in current state")

    orchestrator = Orchestrator()
    await orchestrator.cancel_run(run_id)

    await db.refresh(run)
    return run


@router.get("/{run_id}/logs")
async def stream_logs(
    run_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EventSourceResponse:
    """Stream container logs via SSE."""
    result = await db.execute(select(Run).where(Run.id == run_id))
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    orchestrator = Orchestrator()
    return EventSourceResponse(orchestrator.stream_logs(run_id))
