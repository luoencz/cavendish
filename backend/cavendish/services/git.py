"""Git repository management service."""

import asyncio
import json
import os
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from git import Repo

from cavendish.config import settings


class GitService:
    """Service for cloning and updating git repositories."""

    def __init__(self) -> None:
        self.cache_dir = settings.repos_cache_dir

    def _askpass_path(self) -> Path:
        return settings.cache_dir / "git-askpass.sh"

    def _ensure_askpass_script(self) -> Path:
        """Create an askpass script that reads username/token from env vars."""
        path = self._askpass_path()
        if path.exists():
            return path

        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "#!/bin/sh\n"
            'case \"$1\" in\n'
            "  *Username*)\n"
            "    echo \"${CAVENDISH_GIT_USERNAME:-x-access-token}\"\n"
            "    ;;\n"
            "  *Password*)\n"
            "    echo \"${CAVENDISH_GIT_TOKEN}\"\n"
            "    ;;\n"
            "  *)\n"
            "    echo \"${CAVENDISH_GIT_TOKEN}\"\n"
            "    ;;\n"
            "esac\n"
        )
        os.chmod(path, 0o700)
        return path

    def _git_env(self, token: str) -> dict[str, str]:
        askpass = str(self._ensure_askpass_script())
        env = dict(os.environ)
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["GIT_ASKPASS"] = askpass
        env["CAVENDISH_GIT_USERNAME"] = "x-access-token"
        env["CAVENDISH_GIT_TOKEN"] = token
        return env

    def _run_git(self, args: list[str], *, cwd: Path, env: dict[str, str] | None = None) -> None:
        subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )

    def _get_repo_path(self, repo_url: str) -> Path:
        """Get local cache path for a repository."""
        parsed = urlparse(repo_url)
        # Create path like: cache/repos/github.com/owner/repo
        path_parts = parsed.netloc + parsed.path.rstrip(".git")
        return self.cache_dir / path_parts

    async def clone_or_update(
        self, repo_url: str, branch: str = "main", token: str | None = None
    ) -> dict[str, Any]:
        """Clone a repository or pull latest changes."""
        return await asyncio.to_thread(self._clone_or_update_sync, repo_url, branch, token)

    def _clone_or_update_sync(
        self, repo_url: str, branch: str, token: str | None
    ) -> dict[str, Any]:
        """Synchronous implementation of clone_or_update."""
        repo_path = self._get_repo_path(repo_url)

        if token:
            env = self._git_env(token)
            if repo_path.exists():
                self._run_git(["fetch", "origin"], cwd=repo_path, env=env)
                self._run_git(["checkout", branch], cwd=repo_path, env=env)
                self._run_git(["pull", "origin", branch], cwd=repo_path, env=env)
            else:
                repo_path.parent.mkdir(parents=True, exist_ok=True)
                self._run_git(
                    [
                        "clone",
                        "--branch",
                        branch,
                        repo_url,
                        str(repo_path),
                    ],
                    cwd=repo_path.parent,
                    env=env,
                )
        else:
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
