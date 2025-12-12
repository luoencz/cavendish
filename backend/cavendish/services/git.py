"""Git repository management service."""

import asyncio
import json
import os
import subprocess
import tomllib
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from git import Repo

from cavendish.config import settings


class GitService:
    """Service for cloning and updating git repositories."""

    def __init__(self) -> None:
        self.cache_dir = settings.repos_cache_dir

    def _sanitize_path_segment(self, value: str) -> str:
        value = value.strip()
        if not value:
            return "_"
        return "".join(ch if ch.isalnum() or ch in ("-", "_", ".", "@") else "_" for ch in value)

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

    def _get_repo_path(self, repo_url: str, *, branch: str, subdirectory: str | None) -> Path:
        """Get local cache path for a repository.

        The path is unique per (repo_url, branch, subdirectory) so that sparse-checkout state
        doesn't collide across different experiments within the same monorepo.
        """
        parsed = urlparse(repo_url)
        raw_path = parsed.path.removeprefix("/")
        if raw_path.endswith(".git"):
            raw_path = raw_path[:-4]

        parts: list[str] = [self._sanitize_path_segment(parsed.netloc)]
        parts.extend(self._sanitize_path_segment(p) for p in raw_path.split("/") if p)
        parts.append(self._sanitize_path_segment(branch))

        if subdirectory:
            parts.extend(
                self._sanitize_path_segment(p) for p in subdirectory.strip("/").split("/") if p
            )

        return self.cache_dir.joinpath(*parts)

    async def clone_or_update(
        self,
        repo_url: str,
        branch: str = "main",
        *,
        subdirectory: str | None = None,
        token: str | None = None,
        read_experiment_metadata: bool = False,
    ) -> dict[str, Any]:
        """Clone a repository or pull latest changes."""
        return await asyncio.to_thread(
            self._clone_or_update_sync,
            repo_url,
            branch,
            subdirectory,
            token,
            read_experiment_metadata,
        )

    def _clone_or_update_sync(
        self,
        repo_url: str,
        branch: str,
        subdirectory: str | None,
        token: str | None,
        read_experiment_metadata: bool,
    ) -> dict[str, Any]:
        """Synchronous implementation of clone_or_update."""
        repo_path = self._get_repo_path(repo_url, branch=branch, subdirectory=subdirectory)
        env = self._git_env(token) if token else None

        if repo_path.exists():
            self._run_git(["remote", "set-url", "origin", repo_url], cwd=repo_path, env=env)
            # Keep it shallow + updated for the requested branch.
            self._run_git(["fetch", "--depth", "1", "origin", branch], cwd=repo_path, env=env)
        else:
            repo_path.parent.mkdir(parents=True, exist_ok=True)
            self._run_git(
                [
                    "clone",
                    "--depth",
                    "1",
                    "--filter=blob:none",
                    "--no-checkout",
                    "--branch",
                    branch,
                    "--single-branch",
                    repo_url,
                    str(repo_path),
                ],
                cwd=repo_path.parent,
                env=env,
            )

        # Configure sparse checkout.
        if subdirectory:
            self._run_git(["sparse-checkout", "init", "--cone"], cwd=repo_path, env=env)
            self._run_git(["sparse-checkout", "set", subdirectory], cwd=repo_path, env=env)
        else:
            # Non-cone mode so we can include root files.
            self._run_git(["sparse-checkout", "init", "--no-cone"], cwd=repo_path, env=env)
            self._run_git(
                [
                    "sparse-checkout",
                    "set",
                    "/Dockerfile",
                    "/cavendish-registry.yaml",
                    "/pyproject.toml",
                    "/src/",
                ],
                cwd=repo_path,
                env=env,
            )

        # Move working tree to the latest origin/<branch>.
        self._run_git(["checkout", "-B", branch, f"origin/{branch}"], cwd=repo_path, env=env)

        checkout_root = repo_path / subdirectory if subdirectory else repo_path

        metadata: dict[str, Any] = {}
        if read_experiment_metadata:
            metadata = self._read_experiment_metadata(
                experiment_root=checkout_root,
                git_repo_root=repo_path,
                env=env,
            )

        return {
            "name": metadata.get("name", checkout_root.name),
            "cache_path": str(checkout_root),
            "parameter_schema": metadata.get("parameter_schema"),
        }

    def _read_experiment_metadata(
        self,
        *,
        experiment_root: Path,
        git_repo_root: Path,
        env: dict[str, str] | None,
    ) -> dict[str, Any]:
        """Read and validate experiment metadata from `pyproject.toml`."""
        dockerfile = experiment_root / "Dockerfile"
        if not dockerfile.exists():
            raise ValueError("Missing required file: Dockerfile")

        pyproject_path = experiment_root / "pyproject.toml"
        if not pyproject_path.exists():
            raise ValueError("Missing required file: pyproject.toml")

        pyproject = tomllib.loads(pyproject_path.read_bytes())
        project = pyproject.get("project")
        if not isinstance(project, dict):
            raise ValueError("pyproject.toml must contain a [project] table")

        name = project.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                "pyproject.toml [project].name is required and must be a non-empty string"
            )

        package_name = name.strip().lower().replace("-", "_").replace(".", "_")
        init_py = experiment_root / "src" / package_name / "__init__.py"
        if not init_py.exists():
            raise ValueError(f"Missing required python package: src/{package_name}/__init__.py")

        parameter_schema: dict[str, Any] | None = None
        tool = pyproject.get("tool")
        if isinstance(tool, dict):
            cavendish_tool = tool.get("cavendish")
            if isinstance(cavendish_tool, dict):
                schema_path = cavendish_tool.get("parameters_schema_path")
                if schema_path is not None:
                    if not isinstance(schema_path, str) or not schema_path.strip():
                        raise ValueError(
                            "pyproject.toml [tool.cavendish].parameters_schema_path must be a "
                            "non-empty string"
                        )

                    schema_rel = Path(schema_path)
                    if schema_rel.is_absolute() or ".." in schema_rel.parts:
                        raise ValueError("parameters_schema_path must be a safe repo-relative path")

                    schema_file = experiment_root / schema_rel
                    if not schema_file.exists():
                        repo_rel = schema_file.relative_to(git_repo_root)
                        self._run_git(
                            ["sparse-checkout", "add", str(repo_rel)],
                            cwd=git_repo_root,
                            env=env,
                        )

                    if not schema_file.exists():
                        raise ValueError(f"Parameter schema file not found: {schema_path}")

                    loaded = json.loads(schema_file.read_text())
                    if not isinstance(loaded, dict):
                        raise ValueError("Parameter schema JSON must be an object")
                    parameter_schema = loaded

        return {
            "name": name.strip(),
            "parameter_schema": parameter_schema,
        }

    async def validate_experiment(self, repo_path: str) -> bool:
        """Validate that a repository has required experiment structure."""
        path = Path(repo_path)
        return await asyncio.to_thread(self._validate_sync, path)

    def _validate_sync(self, repo_path: Path) -> bool:
        """Synchronous validation check."""
        self._read_experiment_metadata(experiment_root=repo_path, git_repo_root=repo_path, env=None)
        return True

    async def get_commit_hash(self, repo_path: str) -> str:
        """Get current commit hash of repository."""
        return await asyncio.to_thread(self._get_commit_hash_sync, repo_path)

    def _get_commit_hash_sync(self, repo_path: str) -> str:
        """Synchronous commit hash retrieval."""
        repo = Repo(repo_path)
        return repo.head.commit.hexsha
