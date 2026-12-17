"""Brand theme definitions and lightweight CSS for the Streamlit dashboard."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BrandTheme:
    slug: str
    display_name: str
    accent_hex: str
    soft_bg_hex: str


_THEMES: dict[str, BrandTheme] = {
    "saas": BrandTheme("saas", "SaaS", "#4F46E5", "#EEF2FF"),
    "fitness": BrandTheme("fitness", "Fitness", "#059669", "#ECFDF5"),
    "fashion": BrandTheme("fashion", "Fashion", "#E11D48", "#FFF1F2"),
    "retail": BrandTheme("retail", "Retail", "#0284C7", "#F0F9FF"),
}
_DEFAULT_THEME = BrandTheme("brand", "Brand", "#334155", "#F8FAFC")


def get_brand_theme(brand_slug: str | None) -> BrandTheme:
    if not brand_slug:
        return _DEFAULT_THEME
    return _THEMES.get(
        brand_slug.lower(),
        BrandTheme(brand_slug, brand_slug.title(), _DEFAULT_THEME.accent_hex, _DEFAULT_THEME.soft_bg_hex),
    )


def build_dashboard_css(theme: BrandTheme) -> str:
    """Return CSS tuned for a clean marketing-analytics demo layout."""
    return f"""
    <style>
    .cia-brand-chip {{
        display: inline-flex;
        align-items: center;
        gap: 0.45rem;
        padding: 0.3rem 0.75rem;
        border-radius: 999px;
        background: {theme.soft_bg_hex};
        color: {theme.accent_hex};
        border: 1px solid {theme.accent_hex}33;
        font-weight: 600;
        font-size: 0.85rem;
    }}
    .cia-card {{
        border: 1px solid #E2E8F0;
        border-left: 4px solid {theme.accent_hex};
        border-radius: 0.65rem;
        padding: 1rem 1.1rem;
        margin-bottom: 0.9rem;
        background: #FFFFFF;
    }}
    .cia-area-badge {{
        display: inline-block;
        padding: 0.15rem 0.55rem;
        border-radius: 0.35rem;
        background: {theme.soft_bg_hex};
        color: {theme.accent_hex};
        font-size: 0.75rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        margin-bottom: 0.4rem;
    }}
    .cia-inference-badge {{
        display: inline-block;
        padding: 0.15rem 0.55rem;
        border-radius: 0.35rem;
        background: #FEF3C7;
        color: #92400E;
        font-size: 0.75rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.04em;
    }}
    .cia-evidence-box {{
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 0.5rem;
        padding: 0.65rem 0.85rem;
        margin-top: 0.55rem;
        font-size: 0.88rem;
    }}
    .cia-assumption-box {{
        background: #FFFBEB;
        border: 1px solid #FDE68A;
        border-radius: 0.5rem;
        padding: 0.65rem 0.85rem;
        margin-top: 0.5rem;
        font-size: 0.88rem;
    }}
    </style>
    """
