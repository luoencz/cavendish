"""Registry parsing and validation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

_SAFE_IDENTIFIER_RE = re.compile(r"^[a-zA-Z0-9_-]+$")


@dataclass(frozen=True)
class RegistryEntry:
    name: str
    url: str
    subdirectory: str | None


@dataclass(frozen=True)
class ParsedRegistry:
    name: str
    experiments: list[RegistryEntry]


def parse_registry_yaml(path: Path) -> ParsedRegistry:
    """Parse and validate a cavendish registry YAML file."""
    raw = yaml.safe_load(path.read_text())
    if not isinstance(raw, dict):
        raise ValueError("Registry YAML must be a mapping/object at top level")

    name = raw.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Registry 'name' is required and must be a non-empty string")
    if not _SAFE_IDENTIFIER_RE.fullmatch(name):
        raise ValueError("Registry 'name' must match [a-zA-Z0-9_-]+")

    experiments_raw = raw.get("experiments")
    if not isinstance(experiments_raw, list):
        raise ValueError("Registry 'experiments' is required and must be a list")

    experiments: list[RegistryEntry] = []
    seen: set[str] = set()
    for idx, item in enumerate(experiments_raw):
        if not isinstance(item, dict):
            raise ValueError(f"experiments[{idx}] must be a mapping/object")

        exp_name = item.get("name")
        if not isinstance(exp_name, str) or not exp_name.strip():
            raise ValueError(
                f"experiments[{idx}].name is required and must be a non-empty string"
            )
        if exp_name in seen:
            raise ValueError(f"Duplicate experiment name in registry: {exp_name}")
        seen.add(exp_name)

        url = item.get("url")
        if not isinstance(url, str) or not url.strip():
            raise ValueError(f"experiments[{idx}].url is required and must be a non-empty string")

        subdirectory = item.get("subdirectory")
        if subdirectory is not None and (
            not isinstance(subdirectory, str) or not subdirectory.strip()
        ):
            raise ValueError(
                f"experiments[{idx}].subdirectory must be a non-empty string when provided"
            )

        experiments.append(
            RegistryEntry(
                name=exp_name,
                url=url,
                subdirectory=subdirectory,
            )
        )

    return ParsedRegistry(name=name, experiments=experiments)


