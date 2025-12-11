"""Configuration settings with XDG-compliant paths."""

import os
from pathlib import Path

from pydantic_settings import BaseSettings


def get_xdg_data_home() -> Path:
    """Get XDG_DATA_HOME or default to ~/.local/share."""
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))


def get_xdg_cache_home() -> Path:
    """Get XDG_CACHE_HOME or default to ~/.cache."""
    return Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))


class Settings(BaseSettings):
    """Application settings."""

    # Database
    database_url: str = ""

    # Paths
    data_dir: Path = get_xdg_data_home() / "cavendish"
    cache_dir: Path = get_xdg_cache_home() / "cavendish"

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    debug: bool = False

    # Docker
    docker_timeout: int = 300

    # Secrets
    credentials_key: str = ""

    model_config = {"env_prefix": "CAVENDISH_"}

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Set default database URL based on data_dir if not explicitly set
        if not self.database_url:
            self.database_url = f"sqlite+aiosqlite:///{self.data_dir / 'cavendish.db'}"

    @property
    def repos_cache_dir(self) -> Path:
        """Directory for cached git repositories."""
        return self.cache_dir / "repos"

    @property
    def results_dir(self) -> Path:
        """Directory for run results."""
        return self.data_dir / "results"

    def ensure_dirs(self) -> None:
        """Create all required directories."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.repos_cache_dir.mkdir(parents=True, exist_ok=True)
        self.results_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
