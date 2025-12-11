"""Git repository management service."""

import asyncio
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from git import Repo

from cavendish.config import settings


class GitService:
    """Service for cloning and updating git repositories."""

    def __init__(self) -> None:
        self.cache_dir = settings.repos_cache_dir

    def _get_repo_path(self, repo_url: str) -> Path:
        """Get local cache path for a repository."""
        parsed = urlparse(repo_url)
        # Create path like: cache/repos/github.com/owner/repo
        path_parts = parsed.netloc + parsed.path.rstrip(".git")
        return self.cache_dir / path_parts

    async def clone_or_update(self, repo_url: str, branch: str = "main") -> dict[str, Any]:
        """Clone a repository or pull latest changes."""
        return await asyncio.to_thread(self._clone_or_update_sync, repo_url, branch)

    def _clone_or_update_sync(self, repo_url: str, branch: str) -> dict[str, Any]:
        """Synchronous implementation of clone_or_update."""
        repo_path = self._get_repo_path(repo_url)

        if repo_path.exists():
            repo = Repo(repo_path)
            origin = repo.remotes.origin
            origin.fetch()
            repo.git.checkout(branch)
            origin.pull()
        else:
            repo_path.parent.mkdir(parents=True, exist_ok=True)
            Repo.clone_from(repo_url, repo_path, branch=branch)

        # Read cavendish.json for metadata
        metadata = self._read_metadata(repo_path)

        return {
            "name": metadata.get("name", repo_path.name),
            "cache_path": str(repo_path),
            "parameter_schema": metadata.get("parameters"),
        }

    def _read_metadata(self, repo_path: Path) -> dict[str, Any]:
        """Read cavendish.json from repository."""
        metadata_file = repo_path / "cavendish.json"
        if metadata_file.exists():
            return json.loads(metadata_file.read_text())
        return {}

    async def validate_experiment(self, repo_path: str) -> bool:
        """Validate that a repository has required experiment structure."""
        path = Path(repo_path)
        return await asyncio.to_thread(self._validate_sync, path)

    def _validate_sync(self, repo_path: Path) -> bool:
        """Synchronous validation check."""
        required_files = ["Dockerfile", "cavendish.json"]
        return all((repo_path / f).exists() for f in required_files)

    async def get_commit_hash(self, repo_path: str) -> str:
        """Get current commit hash of repository."""
        return await asyncio.to_thread(self._get_commit_hash_sync, repo_path)

    def _get_commit_hash_sync(self, repo_path: str) -> str:
        """Synchronous commit hash retrieval."""
        repo = Repo(repo_path)
        return repo.head.commit.hexsha
