"""Storage service using fsspec for flexible file access."""

import asyncio
import os

import fsspec

from cavendish.schemas import ResultFile


class StorageService:
    """Service for managing result storage using fsspec."""

    def __init__(self) -> None:
        # Use local filesystem by default, but fsspec enables easy extension
        self.fs = fsspec.filesystem("file")

    async def list_files(self, base_path: str, subpath: str = "") -> list[ResultFile]:
        """List files in a results directory."""
        return await asyncio.to_thread(self._list_files_sync, base_path, subpath)

    def _list_files_sync(self, base_path: str, subpath: str = "") -> list[ResultFile]:
        """Synchronous file listing."""
        full_path = os.path.join(base_path, subpath) if subpath else base_path

        if not self.fs.exists(full_path):
            return []

        files = []
        for item in self.fs.ls(full_path, detail=True):
            name = os.path.basename(item["name"])
            rel_path = os.path.relpath(item["name"], base_path)
            files.append(
                ResultFile(
                    name=name,
                    path=rel_path,
                    size=item.get("size", 0),
                    is_directory=item["type"] == "directory",
                )
            )
        return files

    async def get_file_path(self, base_path: str, subpath: str) -> str | None:
        """Get full path to a file, verifying it exists."""
        return await asyncio.to_thread(self._get_file_path_sync, base_path, subpath)

    def _get_file_path_sync(self, base_path: str, subpath: str) -> str | None:
        """Synchronous file path resolution."""
        # Prevent path traversal
        full_path = os.path.normpath(os.path.join(base_path, subpath))
        if not full_path.startswith(os.path.normpath(base_path)):
            return None

        if self.fs.exists(full_path) and self.fs.isfile(full_path):
            return full_path
        return None

    async def copy_results(self, source: str, destination: str) -> None:
        """Copy results from one location to another."""
        await asyncio.to_thread(self._copy_sync, source, destination)

    def _copy_sync(self, source: str, destination: str) -> None:
        """Synchronous copy operation."""
        if self.fs.isdir(source):
            self.fs.copy(source, destination, recursive=True)
        else:
            self.fs.copy(source, destination)

    async def delete_results(self, path: str) -> None:
        """Delete results at path."""
        await asyncio.to_thread(self._delete_sync, path)

    def _delete_sync(self, path: str) -> None:
        """Synchronous delete operation."""
        if self.fs.exists(path):
            self.fs.rm(path, recursive=True)
