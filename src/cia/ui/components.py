"""Reusable Streamlit presentation components for the 3-tab dashboard."""

from __future__ import annotations

import html
from typing import Sequence

import pandas as pd
import streamlit as st

from cia.agent.strategist import EvidenceFact, Recommendation, StrategistResult
from cia.data.metrics import calculate_metrics, summarize_performance
from cia.data.schema import PostRecord, ValidationResult
from cia.memory.activity import ActivityEvent
from cia.memory.store import ReflectResult
from cia.ui.services import DashboardSummary
from cia.ui.state import DataProvenance
from cia.ui.styles import BrandTheme


_AREA_LABELS = {
    "topic": "Topic Strategy",
    "format": "Format Mix",
    "voice": "Brand Voice",
    "gap": "Content Gap",
}


def render_kpi_strip(
    *,
    agency_name: str,
    theme: BrandTheme,
    summary: DashboardSummary,
    memory_status: str,
    reflection: ReflectResult | None,
) -> None:
    """Render the top 4-card KPI strip without exposing internal bank IDs."""
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Active Workspace", f"{theme.display_name}", delta=agency_name, delta_color="off")
    with col2:
        rate_note = f"{summary.known_rate_count} with engagement rate"
        st.metric("Validated Posts", str(summary.post_count), delta=rate_note, delta_color="off")
    with col3:
        ratio_note = (
            f"{summary.top_format_ratio:.2f}x platform median"
            if summary.top_format_ratio is not None
            else "Needs >= 5 rated posts"
        )
        st.metric("Top Format", summary.top_format_label, delta=ratio_note, delta_color="off")
    with col4:
        refl_note = (
            f"Reflection: {reflection.based_on_count} memories"
            if reflection is not None
            else "Reflection not run yet"
        )
        st.metric("Hindsight Memory", memory_status.title(), delta=refl_note, delta_color="off")


def render_provenance_banner(provenance: DataProvenance) -> None:
    """Display an unmistakable, persistent data-source indicator for the active brand."""
    if provenance.kind == "synthetic_demo":
        filename = html.escape(provenance.filename or "demo.csv")
        loaded_at = html.escape(provenance.loaded_at_utc or "this session")
        st.markdown(
            "<div class='cia-provenance cia-provenance-demo'>"
            "<strong>DATA SOURCE: SYNTHETIC DEMO DATA</strong> — "
            f"Loaded from <code>{filename}</code> ({provenance.row_count} rows, {loaded_at}). "
            "Demonstration dataset only, not real client data."
            "</div>",
            unsafe_allow_html=True,
        )
    elif provenance.kind == "uploaded_csv":
        filename = html.escape(provenance.filename or "uploaded.csv")
        loaded_at = html.escape(provenance.loaded_at_utc or "this session")
        st.markdown(
            "<div class='cia-provenance cia-provenance-uploaded'>"
            "<strong>DATA SOURCE: UPLOADED CLIENT CSV</strong> — "
            f"File: <code>{filename}</code> · {provenance.row_count} validated rows · Loaded {loaded_at}."
            "</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            "<div class='cia-provenance cia-provenance-none'>"
            "<strong>DATA SOURCE: NO DATASET LOADED</strong> — "
            "Upload a client CSV in <strong>3. Upload &amp; Validation</strong> or load a synthetic demo dataset in the sidebar."
            "</div>",
            unsafe_allow_html=True,
        )


def render_recommendation_card(rec: Recommendation) -> None:
    """Render one recommendation with separated Verified Evidence and Assumptions."""
    area_title = html.escape(_AREA_LABELS.get(rec.area, rec.area.title()))
    suggestion = html.escape(rec.suggestion)

    evidence_html = ""
    if rec.evidence:
        items = "".join(
            f"<li><code>{html.escape(fact.id)}</code> "
            f"<strong>[{html.escape(fact.source)}]</strong> "
            f"{html.escape(fact.statement)}</li>"
            for fact in rec.evidence
        )
        evidence_html = (
            "<div class='cia-evidence-box'>"
            "<strong>Verified Evidence</strong>"
            f"<ul style='margin:0.3rem 0 0 1.1rem;padding:0;'>{items}</ul>"
            "</div>"
        )
    else:
        evidence_html = (
            "<div class='cia-evidence-box'>"
            "<strong>Verified Evidence:</strong> None cited (general hypothesis)."
            "</div>"
        )

    assumptions_items = "".join(
        f"<li>{html.escape(item)}</li>" for item in rec.assumptions
    )
    assumptions_html = (
        "<div class='cia-assumption-box'>"
        "<strong>Assumptions (Unverified)</strong>"
        f"<ul style='margin:0.3rem 0 0 1.1rem;padding:0;'>{assumptions_items}</ul>"
        "</div>"
    )

    st.markdown(
        f"<div class='cia-card'>"
        f"<span class='cia-area-badge'>{area_title}</span>"
        f"<div style='font-size:1.02rem;font-weight:600;color:#0F172A;'>{suggestion}</div>"
        f"{evidence_html}"
        f"{assumptions_html}"
        f"</div>",
        unsafe_allow_html=True,
    )


def render_strategist_results(result: StrategistResult) -> None:
    """Render limitations, status banners, and all four recommendation cards."""
    if result.memory_status == "unavailable":
        st.warning("Hindsight memory is currently unavailable. Recommendations below rely only on local history.")
    elif result.memory_status == "partial":
        st.warning("Some Hindsight memory queries failed. Recommendations use only the partial memories shown.")
    elif result.memory_status == "empty":
        st.info("No Hindsight memories were recalled for this brand yet. Retain posts or run reflection to build memory.")

    if result.limitations:
        with st.expander("Data & Memory Limitations", expanded=False):
            for note in result.limitations:
                st.caption(f"• {note}")

    for rec in result.recommendations:
        render_recommendation_card(rec)


def render_memory_panel(
    *,
    result: StrategistResult | None,
    reflection: ReflectResult | None,
    activity_events: Sequence[ActivityEvent],
) -> None:
    """Render recalled Hindsight memories, labeled reflection inference, and activity feed."""
    st.subheader("Hindsight Memory & Activity")

    st.markdown("##### Recalled Brand Memories")
    hindsight_facts: list[EvidenceFact] = (
        [fact for fact in result.evidence if fact.source == "hindsight memory"]
        if result is not None
        else []
    )
    if hindsight_facts:
        for fact in hindsight_facts:
            with st.container(border=True):
                st.caption(f"`{fact.id}` · Hindsight Memory")
                st.write(fact.statement)
    elif result is not None:
        st.caption("No Hindsight memory items were recalled for the last strategy request.")
    else:
        st.caption("Run a strategy request to inspect the exact Hindsight memories recalled for this brand.")

    st.markdown("##### Brand Reflection")
    if reflection is not None:
        st.markdown("<span class='cia-inference-badge'>Inference · Not Raw Fact</span>", unsafe_allow_html=True)
        with st.container(border=True):
            st.write(reflection.text)
            st.caption(f"Synthesized across {reflection.based_on_count} brand memory items.")
    else:
        st.caption("Click **Run Hindsight Reflection** in the sidebar to synthesize patterns across retained memories.")

    st.markdown("##### Live Memory Activity")
    if activity_events:
        rows = [
            {
                "Time (UTC)": event.ts[:19].replace("T", " "),
                "Operation": event.op.upper(),
                "Status": "OK" if event.ok else "FAIL",
                "Summary": event.summary,
                "Count": event.count if event.count is not None else "—",
            }
            for event in reversed(activity_events[-15:])
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    else:
        st.caption("No memory operations recorded in this session yet.")


def render_performance_dashboard(posts: tuple[PostRecord, ...]) -> None:
    """Render platform-normalized format comparisons and row-level metrics."""
    if not posts:
        st.info(
            "No posts loaded for this brand yet. Use **Load Bundled Demo Data** in the sidebar "
            "or upload a CSV in **Upload & Validation**."
        )
        return

    st.caption(
        "Cross-platform guardrail: raw rates are never compared across platforms. "
        "Normalized ratios divide each format's median engagement rate by the same brand and platform's median "
        "(minimum 5 known rates required)."
    )

    summaries = summarize_performance(posts)
    if summaries:
        summary_df = pd.DataFrame([
            {
                "Platform": item.platform.title(),
                "Format": item.content_format,
                "Label": f"{item.platform.title()} · {item.content_format}",
                "Posts": item.post_count,
                "Median Eng. Rate": round(item.median_engagement_rate * 100, 2),
                "Platform Median (%)": round(item.platform_median_engagement_rate * 100, 2),
                "Normalized (x Median)": round(item.normalized_to_platform_median, 2),
            }
            for item in sorted(summaries, key=lambda s: s.normalized_to_platform_median, reverse=True)
        ])
        st.subheader("Normalized Performance by Platform & Format")
        st.bar_chart(summary_df.set_index("Label")["Normalized (x Median)"])
        st.dataframe(
            summary_df.drop(columns=["Label"]),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.warning(
            "No format met the 5-post minimum sample size and non-zero platform median required for comparison."
        )

    frame = calculate_metrics(posts)
    st.subheader("Validated Post Metrics")
    display_cols = [
        "post_id",
        "platform",
        "published_date",
        "content_format",
        "topic",
        "impressions",
        "engagement_rate",
        "engagement_rate_source",
        "click_through_rate",
        "normalized_performance",
        "comparison_status",
        "warnings",
    ]
    visible = frame[[col for col in display_cols if col in frame.columns]].copy()
    if "warnings" in visible.columns:
        visible["warnings"] = visible["warnings"].apply(
            lambda w: ", ".join(w) if w else ""
        )
    st.dataframe(visible, use_container_width=True, hide_index=True)


def render_validation_report(result: ValidationResult) -> None:
    """Render structured row-level validation errors and caption warnings."""
    if result.ok:
        st.success(f"Validated {len(result.rows)} posts cleanly.")
    else:
        st.error(f"Validation failed with {len(result.errors)} error(s). Fix the rows below before retaining.")
        err_df = pd.DataFrame([
            {
                "Row": issue.row if issue.row is not None else "File",
                "Column": issue.column or "—",
                "Message": issue.message,
            }
            for issue in result.errors
        ])
        st.dataframe(err_df, use_container_width=True, hide_index=True)

    if result.warnings:
        st.warning(f"{len(result.warnings)} caption review warning(s) detected.")
        warn_df = pd.DataFrame([
            {
                "Row": issue.row if issue.row is not None else "File",
                "Column": issue.column or "—",
                "Warning": issue.message,
            }
            for issue in result.warnings
        ])
        st.dataframe(warn_df, use_container_width=True, hide_index=True)
