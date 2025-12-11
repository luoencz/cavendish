"""Run lifecycle orchestrator."""

import asyncio
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from cavendish.config import settings
from cavendish.database import async_session_maker
from cavendish.models import Experiment, Run, RunStatus
from cavendish.services.docker import DockerService
from cavendish.services.git import GitService


class Orchestrator:
    """Manages the lifecycle of experiment runs."""

    def __init__(self) -> None:
        self.docker = DockerService()
        self.git = GitService()

    async def start_run(self, run_id: str) -> None:
        """Start an experiment run in the background."""
        asyncio.create_task(self._execute_run(run_id))

    async def _execute_run(self, run_id: str) -> None:
        """Execute a run through its full lifecycle."""
        async with async_session_maker() as db:
            run = await self._get_run(db, run_id)
            if not run:
                return

            experiment = await self._get_experiment(db, run.experiment_id)
            if not experiment:
                await self._fail_run(db, run, "Experiment not found")
                return

            try:
                # Update status to building
                await self._update_status(db, run, RunStatus.BUILDING)

                # Build image
                image_tag = f"cavendish/{experiment.name}:{run.id[:8]}"
                if experiment.cache_path:
                    await self.docker.build_image(experiment.cache_path, image_tag)

                # Update status to running
                await self._update_status(db, run, RunStatus.RUNNING)

                # Prepare output directory
                output_dir = Path(settings.results_dir) / run.id

                # Run container
                container_id = await self.docker.run_container(
                    image_tag,
                    run.parameters,
                    output_dir,
                )

                run.container_id = container_id
                run.output_path = str(output_dir)
                await db.commit()

                # Wait for completion
                result = await self.docker.wait_for_container(container_id)

                if result["status_code"] == 0:
                    await self._complete_run(db, run)
                else:
                    error_msg = result.get("error") or f"Exit code: {result['status_code']}"
                    await self._fail_run(db, run, error_msg)

                # Cleanup container
                await self.docker.remove_container(container_id)

            except Exception as e:
                await self._fail_run(db, run, str(e))

    async def cancel_run(self, run_id: str) -> None:
        """Cancel a running experiment."""
        async with async_session_maker() as db:
            run = await self._get_run(db, run_id)
            if not run:
                return

            if run.container_id:
                await self.docker.stop_container(run.container_id)
                await self.docker.remove_container(run.container_id)

            run.status = RunStatus.CANCELLED
            run.finished_at = datetime.now(UTC)
            await db.commit()

    async def stream_logs(self, run_id: str) -> AsyncGenerator[dict[str, Any], None]:
        """Stream logs for a run via SSE."""
        async with async_session_maker() as db:
            run = await self._get_run(db, run_id)
            if not run or not run.container_id:
                yield {"event": "error", "data": "No container found"}
                return

            try:
                async for log_line in self.docker.get_logs(run.container_id, follow=True):
                    yield {"event": "log", "data": log_line}
            except Exception as e:
                yield {"event": "error", "data": str(e)}

            yield {"event": "done", "data": ""}

    async def _get_run(self, db: AsyncSession, run_id: str) -> Run | None:
        """Get run by ID."""
        result = await db.execute(select(Run).where(Run.id == run_id))
        return result.scalar_one_or_none()

    async def _get_experiment(self, db: AsyncSession, experiment_id: str) -> Experiment | None:
        """Get experiment by ID."""
        result = await db.execute(select(Experiment).where(Experiment.id == experiment_id))
        return result.scalar_one_or_none()

    async def _update_status(self, db: AsyncSession, run: Run, status: RunStatus) -> None:
        """Update run status."""
        run.status = status
        if status == RunStatus.RUNNING:
            run.started_at = datetime.now(UTC)
        await db.commit()

    async def _complete_run(self, db: AsyncSession, run: Run) -> None:
        """Mark run as completed."""
        run.status = RunStatus.COMPLETED
        run.finished_at = datetime.now(UTC)
        await db.commit()

    async def _fail_run(self, db: AsyncSession, run: Run, error_message: str) -> None:
        """Mark run as failed."""
        run.status = RunStatus.FAILED
        run.error_message = error_message
        run.finished_at = datetime.now(UTC)
        await db.commit()
