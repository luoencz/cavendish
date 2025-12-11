"""Docker container management service."""

import asyncio
import json
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

import docker
from docker.errors import ImageNotFound

from cavendish.config import settings


class DockerService:
    """Service for building and running Docker containers."""

    def __init__(self) -> None:
        self.client = docker.from_env()
        self.timeout = settings.docker_timeout

    async def build_image(self, repo_path: str, tag: str) -> str:
        """Build Docker image from a repository's Dockerfile."""
        return await asyncio.to_thread(self._build_image_sync, repo_path, tag)

    def _build_image_sync(self, repo_path: str, tag: str) -> str:
        """Synchronous image build."""
        image, logs = self.client.images.build(
            path=repo_path,
            tag=tag,
            rm=True,
        )
        return image.id

    async def run_container(
        self,
        image_tag: str,
        parameters: dict[str, Any] | None,
        output_dir: Path,
    ) -> str:
        """Run a container with the given parameters."""
        return await asyncio.to_thread(
            self._run_container_sync, image_tag, parameters, output_dir
        )

    def _run_container_sync(
        self,
        image_tag: str,
        parameters: dict[str, Any] | None,
        output_dir: Path,
    ) -> str:
        """Synchronous container run."""
        output_dir.mkdir(parents=True, exist_ok=True)

        # Prepare parameters as JSON input
        params_json = json.dumps(parameters or {})

        container = self.client.containers.run(
            image_tag,
            stdin_open=True,
            detach=True,
            volumes={
                str(output_dir): {"bind": "/output", "mode": "rw"},
            },
            environment={
                "CAV_OUT_DIR": "/output",
            },
        )

        # Send parameters via stdin if container supports it
        if parameters:
            socket = container.attach_socket(params={"stdin": 1, "stream": 1})
            socket._sock.sendall(params_json.encode() + b"\n")
            socket.close()

        return container.id

    async def wait_for_container(self, container_id: str) -> dict[str, Any]:
        """Wait for container to complete and return result."""
        return await asyncio.to_thread(self._wait_sync, container_id)

    def _wait_sync(self, container_id: str) -> dict[str, Any]:
        """Synchronous wait for container."""
        container = self.client.containers.get(container_id)
        result = container.wait(timeout=self.timeout)
        return {
            "status_code": result["StatusCode"],
            "error": result.get("Error"),
        }

    async def get_logs(self, container_id: str, follow: bool = False) -> AsyncGenerator[str, None]:
        """Get container logs, optionally following."""
        container = self.client.containers.get(container_id)
        if follow:
            for log in container.logs(stream=True, follow=True):
                yield log.decode("utf-8", errors="replace")
        else:
            yield container.logs().decode("utf-8", errors="replace")

    async def stop_container(self, container_id: str) -> None:
        """Stop a running container."""
        await asyncio.to_thread(self._stop_sync, container_id)

    def _stop_sync(self, container_id: str) -> None:
        """Synchronous container stop."""
        container = self.client.containers.get(container_id)
        container.stop()

    async def remove_container(self, container_id: str) -> None:
        """Remove a container."""
        await asyncio.to_thread(self._remove_sync, container_id)

    def _remove_sync(self, container_id: str) -> None:
        """Synchronous container removal."""
        container = self.client.containers.get(container_id)
        container.remove(force=True)

    async def image_exists(self, tag: str) -> bool:
        """Check if an image exists locally."""
        try:
            self.client.images.get(tag)
            return True
        except ImageNotFound:
            return False
