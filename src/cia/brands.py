"""Agency login and the server-side registry that mints brand contexts.

The shared passwords here are demo-grade authentication, not production identity.
"""

from __future__ import annotations

import hmac
import json
import os
import re
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from cia.config import Settings, get_settings


class AuthError(ValueError):
    """A login failed without revealing whether the agency or password was wrong."""


class BrandAccessError(PermissionError):
    """The requested brand is unknown or is not owned by the requested agency."""


_BRANDS = {
    "growthcraft": ("saas", "fitness", "fashion"),
    "otheragency": ("retail",),
}
_AGENCY_NAMES = {"growthcraft": "GrowthCraft Media", "otheragency": "Northwind Agency"}
_MINT = object()
_BANK_ID = re.compile(r"^cia-[a-z0-9]+-[a-z0-9]+-[0-9a-f]{8}$")


@dataclass(frozen=True)
class BrandContext:
    agency_id: str
    brand_slug: str
    brand_id: str
    bank_id: str
    _mint: object = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        # Python callers can inspect private names, so this is a guardrail backed by
        # resolve() and tests, not a security boundary against hostile code.
        if self._mint is not _MINT:
            raise BrandAccessError("Brand contexts must be created by the registry.")


class Registry:
    """Persist opaque Hindsight bank IDs and resolve authorized brand contexts."""

    def __init__(self, path: str | Path | None = None, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.path = Path(path) if path is not None else Path(self.settings.registry_path)

    def login(self, agency_id: str, password: str) -> str:
        expected = self.settings.demo_agencies.get(agency_id, "")
        # Comparing a placeholder when the agency is unknown keeps the response generic.
        supplied = password if isinstance(password, str) else ""
        valid = hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8"))
        if not expected or not valid:
            raise AuthError("Agency or password is incorrect.")
        return _AGENCY_NAMES[agency_id]

    def list_brands(self, agency_id: str) -> list[str]:
        if agency_id not in _BRANDS or agency_id not in self.settings.demo_agencies:
            return []
        return list(_BRANDS[agency_id])

    def resolve(self, agency_id: str, brand_slug: str) -> BrandContext:
        if brand_slug not in _BRANDS.get(agency_id, ()):
            raise BrandAccessError("This agency cannot access the requested brand.")
        registry = self._read()
        entry = registry.get(agency_id, {}).get(brand_slug)
        if entry is None:
            entry = {
                "brand_id": f"{agency_id}-{brand_slug}",
                "bank_id": f"cia-{agency_id}-{brand_slug}-{uuid.uuid4().hex[:8]}",
            }
            registry.setdefault(agency_id, {})[brand_slug] = entry
            self._write(registry)
        if not _BANK_ID.fullmatch(entry.get("bank_id", "")):
            raise BrandAccessError("The stored brand registry entry is invalid.")
        return BrandContext(
            agency_id=agency_id,
            brand_slug=brand_slug,
            brand_id=entry["brand_id"],
            bank_id=entry["bank_id"],
            _mint=_MINT,
        )

    def _read(self) -> dict:
        try:
            with self.path.open("r", encoding="utf-8") as stream:
                value = json.load(stream)
            return value if isinstance(value, dict) else {}
        except FileNotFoundError:
            return {}

    def _write(self, value: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_name = None
        try:
            with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", dir=self.path.parent,
                prefix=f".{self.path.name}.", suffix=".tmp", delete=False
            ) as stream:
                temp_name = stream.name
                json.dump(value, stream, indent=2, sort_keys=True)
                stream.write("\n")
            os.replace(temp_name, self.path)
        finally:
            if temp_name and os.path.exists(temp_name):
                os.unlink(temp_name)
