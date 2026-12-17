"""Thin Streamlit entrypoint for Content Intelligence Agent."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cia.agent.prompts import MAX_REQUEST_CHARS  # noqa: E402
from cia.agent.strategist import StrategistError, StrategistInputError  # noqa: E402
from cia.brands import AuthError, BrandAccessError, Registry  # noqa: E402
from cia.config import ConfigError, Settings, get_settings  # noqa: E402
from cia.data.schema import ALLOWED_PLATFORMS, MAX_CSV_BYTES, MAX_ROWS, OPTIONAL_COLUMNS, REQUIRED_COLUMNS  # noqa: E402
from cia.memory.store import MemoryUnavailable  # noqa: E402
from cia.ui.components import (  # noqa: E402
    render_kpi_strip,
    render_memory_panel,
    render_performance_dashboard,
    render_provenance_banner,
    render_strategist_results,
    render_validation_report,
)
from cia.ui.services import (  # noqa: E402
    build_csv_template,
    build_dashboard_summary,
    has_bundled_demo,
    load_bundled_demo,
    resolve_brand_context,
    retain_validated_posts,
    run_brand_reflection,
    run_strategy_request,
    validate_uploaded_csv,
)
from cia.ui.state import (  # noqa: E402
    ACTIVE_BRAND_SLUG,
    AUTH_AGENCY_ID,
    AUTH_AGENCY_NAME,
    DataProvenance,
    clear_session_state,
    get_activity_log,
    get_brand_posts,
    get_brand_provenance,
    get_brand_reflection,
    get_brand_retain_status,
    get_brand_strategy,
    init_session_state,
    set_authenticated_agency,
    set_brand_posts,
    set_brand_reflection,
    set_brand_retain_status,
    set_brand_strategy,
    set_brand_validation,
    utc_timestamp_label,
)
from cia.ui.styles import build_dashboard_css, get_brand_theme  # noqa: E402


_AGENCY_OPTIONS = {
    "growthcraft": "GrowthCraft Media",
    "otheragency": "Northwind Agency",
}

_QUICK_PROMPTS = (
    "What should we post next week?",
    "Which content formats are outperforming our platform median?",
    "What topics are overused and where are our content gaps?",
)


def _render_login(registry: Registry) -> None:
    st.title("Content Intelligence Agent")
    st.caption("Brand-isolated content memory and strategy for marketing agencies.")

    _, center, _ = st.columns([1, 1.4, 1])
    with center:
        with st.container(border=True):
            st.subheader("Agency Sign In")
            st.caption("Demo-grade shared credentials from local environment configuration.")
            with st.form("cia_login_form"):
                agency_id = st.selectbox(
                    "Agency",
                    options=list(_AGENCY_OPTIONS.keys()),
                    format_func=lambda key: _AGENCY_OPTIONS[key],
                )
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Sign in", use_container_width=True, type="primary")

            if submitted:
                try:
                    agency_name = registry.login(agency_id, password)
                except AuthError as exc:
                    st.error(str(exc))
                    return
                brands = registry.list_brands(agency_id)
                set_authenticated_agency(
                    st.session_state,
                    agency_id=agency_id,
                    agency_name=agency_name,
                    default_brand=brands[0] if brands else None,
                )
                st.rerun()


def main() -> None:
    st.set_page_config(
        page_title="Content Intelligence Agent",
        page_icon="📊",
        layout="wide",
    )
    init_session_state(st.session_state)

    try:
        settings: Settings = get_settings()
    except ConfigError as exc:
        st.error(f"Configuration error: {exc} Check your .env file against .env.example.")
        return

    registry = Registry(settings=settings)
    agency_id: str | None = st.session_state.get(AUTH_AGENCY_ID)
    agency_name: str | None = st.session_state.get(AUTH_AGENCY_NAME)

    if not agency_id or not agency_name:
        _render_login(registry)
        return

    authorized_brands = registry.list_brands(agency_id)
    if not authorized_brands:
        st.error("No authorized brands are configured for this agency.")
        if st.button("Sign out"):
            clear_session_state(st.session_state)
            st.rerun()
        return

    current_slug = st.session_state.get(ACTIVE_BRAND_SLUG)
    if current_slug not in authorized_brands:
        current_slug = authorized_brands[0]
        st.session_state[ACTIVE_BRAND_SLUG] = current_slug

    try:
        ctx = resolve_brand_context(registry, agency_id, current_slug)
    except (BrandAccessError, PermissionError) as exc:
        st.error(str(exc))
        clear_session_state(st.session_state)
        return

    theme = get_brand_theme(ctx.brand_slug)
    st.markdown(build_dashboard_css(theme), unsafe_allow_html=True)

    activity_log = get_activity_log(st.session_state)
    posts = get_brand_posts(st.session_state, ctx.agency_id, ctx.brand_slug)
    provenance = get_brand_provenance(st.session_state, ctx.agency_id, ctx.brand_slug)
    strategy_result = get_brand_strategy(st.session_state, ctx.agency_id, ctx.brand_slug)
    reflection = get_brand_reflection(st.session_state, ctx.agency_id, ctx.brand_slug)
    retain_status = get_brand_retain_status(st.session_state, ctx.agency_id, ctx.brand_slug)

    with st.sidebar:
        st.markdown(f"### {agency_name}")
        st.markdown(f"<span class='cia-brand-chip'>{theme.display_name} Workspace</span>", unsafe_allow_html=True)
        st.divider()

        selected_slug = st.radio(
            "Client Brand",
            options=authorized_brands,
            index=authorized_brands.index(ctx.brand_slug),
            format_func=lambda slug: get_brand_theme(slug).display_name,
        )
        if selected_slug != ctx.brand_slug:
            st.session_state[ACTIVE_BRAND_SLUG] = selected_slug
            st.rerun()

        st.divider()
        if has_bundled_demo(ctx.brand_slug):
            if st.button("Load Bundled Demo Data", use_container_width=True):
                try:
                    demo_result = load_bundled_demo(registry, ctx.agency_id, ctx.brand_slug)
                except (FileNotFoundError, BrandAccessError) as exc:
                    st.error(str(exc))
                else:
                    if demo_result.ok:
                        set_brand_posts(
                            st.session_state,
                            ctx.agency_id,
                            ctx.brand_slug,
                            demo_result.rows,
                            provenance=DataProvenance(
                                kind="synthetic_demo",
                                label=f"Synthetic Demo Dataset ({ctx.brand_slug}.csv)",
                                filename=f"{ctx.brand_slug}.csv",
                                row_count=len(demo_result.rows),
                                loaded_at_utc=utc_timestamp_label(),
                            ),
                        )
                        st.toast(f"Loaded {len(demo_result.rows)} synthetic {theme.display_name} demo posts.")
                        st.rerun()
                    else:
                        st.error("Bundled demo CSV failed validation.")
        else:
            st.caption(f"No bundled demo CSV for {theme.display_name}. Upload a CSV in Tab 3.")

        if st.button("Run Hindsight Reflection", use_container_width=True):
            with st.spinner("Running Hindsight reflection..."):
                try:
                    refl = run_brand_reflection(
                        registry,
                        ctx.agency_id,
                        ctx.brand_slug,
                        settings=settings,
                        activity=activity_log,
                    )
                    set_brand_reflection(st.session_state, ctx.agency_id, ctx.brand_slug, refl)
                    st.toast("Brand reflection updated.")
                    st.rerun()
                except (MemoryUnavailable, BrandAccessError) as exc:
                    st.error(str(exc))

        st.divider()
        if st.button("Sign out", use_container_width=True):
            clear_session_state(st.session_state)
            st.rerun()

    st.title("Content Intelligence Agent")
    st.caption("Evidence-backed content recommendations powered by isolated Hindsight brand memory and Groq.")

    summary = build_dashboard_summary(posts)
    memory_status = strategy_result.memory_status if strategy_result is not None else "ready"
    render_kpi_strip(
        agency_name=agency_name,
        theme=theme,
        summary=summary,
        memory_status=memory_status,
        reflection=reflection,
    )
    render_provenance_banner(provenance)

    tab_strategist, tab_dashboard, tab_upload = st.tabs([
        "1. Strategist & Memory",
        "2. Performance Dashboard",
        "3. Upload & Validation",
    ])

    with tab_strategist:
        left_col, right_col = st.columns([1.55, 1.0], gap="large")
        with left_col:
            st.subheader(f"{theme.display_name} Content Strategist")
            prompt_key = f"cia_prompt_{ctx.agency_id}_{ctx.brand_slug}"
            if prompt_key not in st.session_state:
                st.session_state[prompt_key] = _QUICK_PROMPTS[0]

            chip_cols = st.columns(len(_QUICK_PROMPTS))
            for idx, preset in enumerate(_QUICK_PROMPTS):
                if chip_cols[idx].button(preset, key=f"preset_{ctx.brand_slug}_{idx}", use_container_width=True):
                    st.session_state[prompt_key] = preset

            with st.form(f"strategy_form_{ctx.brand_slug}"):
                request_text = st.text_area(
                    "Strategy Question",
                    key=prompt_key,
                    max_chars=MAX_REQUEST_CHARS,
                    height=90,
                )
                ask_submitted = st.form_submit_button("Generate Strategy", type="primary")

            if ask_submitted:
                with st.spinner("Recalling brand memory and generating Groq strategy..."):
                    try:
                        res = run_strategy_request(
                            registry,
                            ctx.agency_id,
                            ctx.brand_slug,
                            posts,
                            request_text,
                            settings=settings,
                            activity=activity_log,
                        )
                        set_brand_strategy(st.session_state, ctx.agency_id, ctx.brand_slug, res)
                        strategy_result = res
                    except (StrategistInputError, StrategistError, BrandAccessError) as exc:
                        st.error(str(exc))

            if strategy_result is not None:
                render_strategist_results(strategy_result)
            else:
                st.info(
                    "Ask a strategy question above to generate Topic, Format, Voice, and Gap recommendations "
                    "with separated Verified Evidence and Assumptions."
                )

        with right_col:
            render_memory_panel(
                result=strategy_result,
                reflection=reflection,
                activity_events=activity_log.for_brand(ctx.brand_id, limit=30),
            )

    with tab_dashboard:
        render_performance_dashboard(posts)

    with tab_upload:
        st.subheader(f"CSV Upload & Validation · {theme.display_name}")
        if retain_status is not None:
            if retain_status.ok:
                st.success(retain_status.message)
            else:
                st.warning(retain_status.message)

        with st.expander("Required CSV Schema & Guardrails", expanded=False):
            st.write(f"**Required columns:** {', '.join(REQUIRED_COLUMNS)}")
            st.write(f"**Optional columns:** {', '.join(OPTIONAL_COLUMNS)}")
            st.write(f"**Allowed platforms:** {', '.join(sorted(ALLOWED_PLATFORMS))}")
            st.write(f"**Limits:** {MAX_CSV_BYTES:,} bytes max, {MAX_ROWS:,} rows max.")
            st.caption("Any CSV brand_id column is only checked against the active workspace; it never selects a bank.")
            st.download_button(
                "Download CSV Template",
                data=build_csv_template(),
                file_name="content_template.csv",
                mime="text/csv",
            )

        uploaded = st.file_uploader(
            "Upload brand content CSV",
            type=["csv"],
            key=f"uploader_{ctx.agency_id}_{ctx.brand_slug}",
        )
        if uploaded is not None:
            validation = validate_uploaded_csv(
                registry,
                ctx.agency_id,
                ctx.brand_slug,
                uploaded.getvalue(),
                uploaded.name,
            )
            set_brand_validation(st.session_state, ctx.agency_id, ctx.brand_slug, validation)
            render_validation_report(validation)

            if validation.ok and validation.rows:
                uploaded_provenance = DataProvenance(
                    kind="uploaded_csv",
                    label=f"Uploaded Client CSV: {uploaded.name}",
                    filename=uploaded.name,
                    row_count=len(validation.rows),
                    loaded_at_utc=utc_timestamp_label(),
                )
                col_load, col_retain = st.columns(2)
                if col_load.button("Use in Dashboard Only", use_container_width=True):
                    set_brand_posts(
                        st.session_state,
                        ctx.agency_id,
                        ctx.brand_slug,
                        validation.rows,
                        provenance=uploaded_provenance,
                    )
                    set_brand_retain_status(
                        st.session_state,
                        ctx.agency_id,
                        ctx.brand_slug,
                        ok=True,
                        message=f"Loaded {len(validation.rows)} posts from {uploaded.name} into the {theme.display_name} dashboard (not retained to Hindsight).",
                    )
                    st.rerun()

                if col_retain.button("Use & Retain to Hindsight", type="primary", use_container_width=True):
                    set_brand_posts(
                        st.session_state,
                        ctx.agency_id,
                        ctx.brand_slug,
                        validation.rows,
                        provenance=uploaded_provenance,
                    )
                    with st.spinner("Retaining validated posts and metric summaries to Hindsight..."):
                        try:
                            n_posts, n_summaries = retain_validated_posts(
                                registry,
                                ctx.agency_id,
                                ctx.brand_slug,
                                validation.rows,
                                settings=settings,
                                activity=activity_log,
                            )
                            set_brand_retain_status(
                                st.session_state,
                                ctx.agency_id,
                                ctx.brand_slug,
                                ok=True,
                                message=(
                                    f"Retained {n_posts} posts and {n_summaries} metric summaries from "
                                    f"{uploaded.name} to {theme.display_name} memory. Note: Hindsight "
                                    "extraction and indexing run asynchronously and may take a few seconds "
                                    "before appearing in Recall or Reflection."
                                ),
                            )
                        except (MemoryUnavailable, BrandAccessError, PermissionError) as exc:
                            set_brand_retain_status(
                                st.session_state,
                                ctx.agency_id,
                                ctx.brand_slug,
                                ok=False,
                                message=(
                                    f"Posts from {uploaded.name} are loaded in the dashboard, "
                                    f"but Hindsight retain did not complete: {exc}"
                                ),
                            )
                    st.rerun()


if __name__ == "__main__":
    main()
