"""Environment-backed settings with secret-safe representations."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

from dotenv import load_dotenv


class ConfigError(ValueError):
    """Raised when a required environment setting is missing or a placeholder."""


@dataclass(frozen=True)
class Settings:
    hindsight_base_url: str = field(repr=False)
    hindsight_api_key: str = field(repr=False)
    groq_api_key: str = field(repr=False)
    groq_model: str = "openai/gpt-oss-120b"
    registry_path: Path = Path("data/private/registry.json")
    demo_agencies: Mapping[str, str] = field(default_factory=dict, repr=False)


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value or value.startswith("PUT_"):
        raise ConfigError(f"Missing or placeholder value for {name}.")
    return value


def get_settings() -> Settings:
    """Load the project's .env once per call and return a frozen settings object."""
    project_root = Path(__file__).resolve().parents[2]
    load_dotenv(project_root / ".env")
    agencies = {
        "growthcraft": _required("DEMO_AGENCY_GROWTHCRAFT_PASSWORD"),
        "otheragency": _required("DEMO_AGENCY_OTHER_PASSWORD"),
    }
    return Settings(
        hindsight_base_url=_required("HINDSIGHT_BASE_URL"),
        hindsight_api_key=_required("HINDSIGHT_API_KEY"),
        groq_api_key=_required("GROQ_API_KEY"),
        groq_model=os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b").strip()
        or "openai/gpt-oss-120b",
        registry_path=Path(
            os.environ.get("CIA_REGISTRY_PATH", "data/private/registry.json")
        ),
        demo_agencies=MappingProxyType(agencies),
    )
