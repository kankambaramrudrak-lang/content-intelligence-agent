"""Session state helpers that keep auth and per-brand workspace data isolated."""

from __future__ import annotations

from typing import Any, MutableMapping

from cia.data.schema import PostRecord
from cia.memory.activity import ActivityLog
from cia.memory.store import ReflectResult
from cia.agent.strategist import StrategistResult


AUTH_AGENCY_ID = "cia_agency_id"
AUTH_AGENCY_NAME = "cia_agency_name"
ACTIVE_BRAND_SLUG = "cia_brand_slug"
BRAND_POSTS = "cia_brand_posts"
BRAND_STRATEGY = "cia_brand_strategy"
BRAND_REFLECTION = "cia_brand_reflection"
BRAND_VALIDATION = "cia_brand_validation"
BRAND_RETAIN_STATUS = "cia_brand_retain_status"
ACTIVITY_LOG = "cia_activity_log"


def _brand_key(agency_id: str, brand_slug: str) -> tuple[str, str]:
    return (agency_id, brand_slug)


def init_session_state(state: MutableMapping[str, Any]) -> None:
    """Initialize required session-state containers without trusting stored slugs."""
    state.setdefault(AUTH_AGENCY_ID, None)
    state.setdefault(AUTH_AGENCY_NAME, None)
    state.setdefault(ACTIVE_BRAND_SLUG, None)
    state.setdefault(BRAND_POSTS, {})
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


def set_brand_posts(
    state: MutableMapping[str, Any],
    agency_id: str,
    brand_slug: str,
    posts: tuple[PostRecord, ...] | list[PostRecord],
) -> None:
    init_session_state(state)
    state[BRAND_POSTS][_brand_key(agency_id, brand_slug)] = tuple(posts)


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
