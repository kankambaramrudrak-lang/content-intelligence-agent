"""Session state helpers that keep auth, provenance, and per-brand data isolated."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, MutableMapping

from cia.agent.strategist import StrategistResult
from cia.data.schema import PostRecord, ValidationResult
from cia.memory.activity import ActivityLog
from cia.memory.store import ReflectResult


AUTH_AGENCY_ID = "cia_agency_id"
AUTH_AGENCY_NAME = "cia_agency_name"
ACTIVE_BRAND_SLUG = "cia_brand_slug"
BRAND_POSTS = "cia_brand_posts"
BRAND_PROVENANCE = "cia_brand_provenance"
BRAND_STRATEGY = "cia_brand_strategy"
BRAND_REFLECTION = "cia_brand_reflection"
BRAND_VALIDATION = "cia_brand_validation"
BRAND_RETAIN_STATUS = "cia_brand_retain_status"
ACTIVITY_LOG = "cia_activity_log"


@dataclass(frozen=True)
class DataProvenance:
    """Explicit provenance for a brand's active dataset; never inferred from rows."""

    kind: str  # "none" | "synthetic_demo" | "uploaded_csv"
    label: str
    filename: str | None = None
    row_count: int = 0
    loaded_at_utc: str | None = None


@dataclass(frozen=True)
class RetainStatus:
    """Persisted Hindsight retention outcome shown across Streamlit reruns."""

    ok: bool
    message: str


def _brand_key(agency_id: str, brand_slug: str) -> tuple[str, str]:
    return (agency_id, brand_slug)


def utc_timestamp_label() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def init_session_state(state: MutableMapping[str, Any]) -> None:
    """Initialize required session-state containers without trusting stored slugs."""
    state.setdefault(AUTH_AGENCY_ID, None)
    state.setdefault(AUTH_AGENCY_NAME, None)
    state.setdefault(ACTIVE_BRAND_SLUG, None)
    state.setdefault(BRAND_POSTS, {})
    state.setdefault(BRAND_PROVENANCE, {})
    state.setdefault(BRAND_STRATEGY, {})
    state.setdefault(BRAND_REFLECTION, {})
    state.setdefault(BRAND_VALIDATION, {})
    state.setdefault(BRAND_RETAIN_STATUS, {})
    if ACTIVITY_LOG not in state or not isinstance(state[ACTIVITY_LOG], ActivityLog):
        state[ACTIVITY_LOG] = ActivityLog()


def set_authenticated_agency(
    state: MutableMapping[str, Any],
    *,
    agency_id: str,
    agency_name: str,
    default_brand: str | None,
) -> None:
    """Store authenticated agency identity and reset any prior agency workspace state."""
    clear_session_state(state)
    init_session_state(state)
    state[AUTH_AGENCY_ID] = agency_id
    state[AUTH_AGENCY_NAME] = agency_name
    state[ACTIVE_BRAND_SLUG] = default_brand


def clear_session_state(state: MutableMapping[str, Any]) -> None:
    """Clear authentication and cached workspace state on logout or agency switch."""
    for key in (
        AUTH_AGENCY_ID,
        AUTH_AGENCY_NAME,
        ACTIVE_BRAND_SLUG,
        BRAND_POSTS,
        BRAND_PROVENANCE,
        BRAND_STRATEGY,
        BRAND_REFLECTION,
        BRAND_VALIDATION,
        BRAND_RETAIN_STATUS,
        ACTIVITY_LOG,
    ):
        state.pop(key, None)


def get_activity_log(state: MutableMapping[str, Any]) -> ActivityLog:
    init_session_state(state)
    return state[ACTIVITY_LOG]


def get_brand_posts(
    state: MutableMapping[str, Any], agency_id: str, brand_slug: str
) -> tuple[PostRecord, ...]:
    init_session_state(state)
    return tuple(state[BRAND_POSTS].get(_brand_key(agency_id, brand_slug), ()))


def get_brand_provenance(
    state: MutableMapping[str, Any], agency_id: str, brand_slug: str
) -> DataProvenance:
    init_session_state(state)
    stored = state[BRAND_PROVENANCE].get(_brand_key(agency_id, brand_slug))
    if isinstance(stored, DataProvenance):
        return stored
    return DataProvenance(kind="none", label="No dataset loaded")


def set_brand_posts(
    state: MutableMapping[str, Any],
    agency_id: str,
    brand_slug: str,
    posts: tuple[PostRecord, ...] | list[PostRecord],
    *,
    provenance: DataProvenance | None = None,
) -> None:
    init_session_state(state)
    key = _brand_key(agency_id, brand_slug)
    rows = tuple(posts)
    state[BRAND_POSTS][key] = rows
    if provenance is not None:
        state[BRAND_PROVENANCE][key] = provenance


def get_brand_strategy(
    state: MutableMapping[str, Any], agency_id: str, brand_slug: str
) -> StrategistResult | None:
    init_session_state(state)
    return state[BRAND_STRATEGY].get(_brand_key(agency_id, brand_slug))


def set_brand_strategy(
    state: MutableMapping[str, Any],
    agency_id: str,
    brand_slug: str,
    result: StrategistResult,
) -> None:
    init_session_state(state)
    state[BRAND_STRATEGY][_brand_key(agency_id, brand_slug)] = result


def get_brand_reflection(
    state: MutableMapping[str, Any], agency_id: str, brand_slug: str
) -> ReflectResult | None:
    init_session_state(state)
    return state[BRAND_REFLECTION].get(_brand_key(agency_id, brand_slug))


def set_brand_reflection(
    state: MutableMapping[str, Any],
    agency_id: str,
    brand_slug: str,
    reflection: ReflectResult,
) -> None:
    init_session_state(state)
    state[BRAND_REFLECTION][_brand_key(agency_id, brand_slug)] = reflection


def get_brand_validation(
    state: MutableMapping[str, Any], agency_id: str, brand_slug: str
) -> ValidationResult | None:
    init_session_state(state)
    return state[BRAND_VALIDATION].get(_brand_key(agency_id, brand_slug))


def set_brand_validation(
    state: MutableMapping[str, Any],
    agency_id: str,
    brand_slug: str,
    validation: ValidationResult,
) -> None:
    init_session_state(state)
    state[BRAND_VALIDATION][_brand_key(agency_id, brand_slug)] = validation


def get_brand_retain_status(
    state: MutableMapping[str, Any], agency_id: str, brand_slug: str
) -> RetainStatus | None:
    init_session_state(state)
    return state[BRAND_RETAIN_STATUS].get(_brand_key(agency_id, brand_slug))


def set_brand_retain_status(
    state: MutableMapping[str, Any],
    agency_id: str,
    brand_slug: str,
    *,
    ok: bool,
    message: str,
) -> None:
    init_session_state(state)
    state[BRAND_RETAIN_STATUS][_brand_key(agency_id, brand_slug)] = RetainStatus(
        ok=ok, message=message
    )
