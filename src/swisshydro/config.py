"""Configuration loading (YAML + environment variables)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "config"


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (no extra dependency). Existing environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_yaml(name: str) -> dict[str, Any]:
    path = CONFIG_DIR / name
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


@dataclass(frozen=True)
class Paths:
    root: Path
    data: Path
    raw: Path = field(init=False)
    interim: Path = field(init=False)
    processed: Path = field(init=False)
    external: Path = field(init=False)
    metadata: Path = field(init=False)
    cache: Path = field(init=False)
    outputs: Path = field(init=False)
    reports: Path = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "raw", self.data / "raw")
        object.__setattr__(self, "interim", self.data / "interim")
        object.__setattr__(self, "processed", self.data / "processed")
        object.__setattr__(self, "external", self.data / "external")
        object.__setattr__(self, "metadata", self.data / "metadata")
        object.__setattr__(self, "cache", self.data / "cache")
        object.__setattr__(self, "outputs", self.root / "outputs")
        object.__setattr__(self, "reports", self.root / "reports")

    def ensure(self) -> None:
        for p in (self.raw, self.interim, self.processed, self.external, self.metadata, self.cache,
                  self.outputs, self.reports):
            p.mkdir(parents=True, exist_ok=True)


@dataclass(frozen=True)
class Settings:
    raw: dict[str, Any]
    sources: dict[str, Any]
    regions: dict[str, Any]
    catchments: dict[str, Any]
    model: dict[str, Any]
    scenarios: dict[str, Any]
    paths: Paths

    @property
    def http(self) -> dict[str, Any]:
        h = dict(self.raw.get("http", {}))
        if os.environ.get("SWISSHYDRO_HTTP_TIMEOUT"):
            h["timeout_s"] = float(os.environ["SWISSHYDRO_HTTP_TIMEOUT"])
        return h

    @property
    def reference_period(self) -> tuple[str, str]:
        a, b = self.raw["periods"]["reference_climate"]
        return a, b


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    _load_dotenv(REPO_ROOT / ".env")
    raw = load_yaml("settings.yaml")
    data_dir = Path(os.environ.get("SWISSHYDRO_DATA_DIR", raw["paths"]["data_dir"]))
    if not data_dir.is_absolute():
        data_dir = REPO_ROOT / data_dir
    paths = Paths(root=REPO_ROOT, data=data_dir)
    return Settings(
        raw=raw,
        sources=load_yaml("sources.yaml"),
        regions=load_yaml("regions.yaml"),
        catchments=load_yaml("catchments.yaml"),
        model=load_yaml("model_parameters.yaml"),
        scenarios=load_yaml("climate_scenarios.yaml"),
        paths=paths,
    )
