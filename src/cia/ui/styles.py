"""Brand theme definitions and WCAG AA-oriented CSS for the Streamlit dashboard."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BrandTheme:
    slug: str
    display_name: str
    accent_hex: str
    soft_bg_hex: str


_THEMES: dict[str, BrandTheme] = {
    "saas": BrandTheme("saas", "SaaS", "#3730A3", "#EEF2FF"),
    "fitness": BrandTheme("fitness", "Fitness", "#065F46", "#ECFDF5"),
    "fashion": BrandTheme("fashion", "Fashion", "#9F1239", "#FFF1F2"),
    "retail": BrandTheme("retail", "Retail", "#075985", "#F0F9FF"),
}
_DEFAULT_THEME = BrandTheme("brand", "Brand", "#1E293B", "#F1F5F9")


def get_brand_theme(brand_slug: str | None) -> BrandTheme:
    if not brand_slug:
        return _DEFAULT_THEME
    return _THEMES.get(
        brand_slug.lower(),
        BrandTheme(brand_slug, brand_slug.title(), _DEFAULT_THEME.accent_hex, _DEFAULT_THEME.soft_bg_hex),
    )


def build_dashboard_css(theme: BrandTheme) -> str:
    """Return high-contrast CSS preserving the existing 3-tab marketing dashboard layout."""
    return f"""
    <style>
    /* Base light surface & readable body/secondary text (WCAG AA >= 4.5:1) */
    .stApp {{
        background-color: #F8FAFC;
        color: #0F172A;
    }}
    .stApp p, .stApp li, .stApp label, .stApp span {{
        color: #0F172A;
    }}
    [data-testid="stCaptionContainer"],
    [data-testid="stCaptionContainer"] p {{
        color: #334155 !important;
    }}

    /* Sidebar readability */
    [data-testid="stSidebar"] {{
        background-color: #FFFFFF;
        border-right: 1px solid #CBD5E1;
    }}
    [data-testid="stSidebar"] p,
    [data-testid="stSidebar"] span,
    [data-testid="stSidebar"] label {{
        color: #0F172A !important;
    }}

    /* Tabs & active-tab indicator */
    [data-baseweb="tab-list"] {{
        gap: 0.5rem;
        border-bottom: 1px solid #CBD5E1;
    }}
    button[data-baseweb="tab"] {{
        color: #334155 !important;
        font-weight: 600 !important;
        background: transparent !important;
        padding: 0.55rem 0.9rem !important;
    }}
    button[data-baseweb="tab"][aria-selected="true"] {{
        color: {theme.accent_hex} !important;
        border-bottom: 3px solid {theme.accent_hex} !important;
        background: {theme.soft_bg_hex} !important;
        border-radius: 0.4rem 0.4rem 0 0 !important;
    }}

    /* KPI metric cards */
    [data-testid="stMetric"] {{
        background: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 0.65rem;
        padding: 0.8rem 0.95rem;
    }}
    [data-testid="stMetricLabel"] p {{
        color: #334155 !important;
        font-weight: 600 !important;
    }}
    [data-testid="stMetricValue"] {{
        color: #0F172A !important;
    }}
    [data-testid="stMetricDelta"] {{
        color: #334155 !important;
    }}

    /* Buttons, inputs & uploader */
    .stButton > button,
    .stDownloadButton > button,
    [data-testid="stFormSubmitButton"] > button {{
        border: 1px solid #94A3B8;
        font-weight: 600;
    }}
    .stButton > button[kind="secondary"],
    .stDownloadButton > button[kind="secondary"] {{
        background-color: #FFFFFF;
        color: #0F172A;
    }}
    .stTextInput input,
    .stTextArea textarea,
    [data-testid="stFileUploaderDropzone"] {{
        background-color: #FFFFFF !important;
        color: #0F172A !important;
        border: 1px solid #94A3B8 !important;
    }}

    /* Brand chip & provenance banners */
    .cia-brand-chip {{
        display: inline-flex;
        align-items: center;
        gap: 0.45rem;
        padding: 0.3rem 0.75rem;
        border-radius: 999px;
        background: {theme.soft_bg_hex};
        color: {theme.accent_hex} !important;
        border: 1px solid {theme.accent_hex};
        font-weight: 700;
        font-size: 0.85rem;
    }}
    .cia-provenance {{
        border-radius: 0.6rem;
        padding: 0.65rem 0.95rem;
        margin: 0.5rem 0 0.85rem 0;
        font-size: 0.92rem;
        color: #0F172A !important;
    }}
    .cia-provenance-demo {{
        background: #FEF3C7;
        border: 1px solid #D97706;
        color: #451A03 !important;
    }}
    .cia-provenance-uploaded {{
        background: #ECFDF5;
        border: 1px solid #047857;
        color: #064E3B !important;
    }}
    .cia-provenance-none {{
        background: #F1F5F9;
        border: 1px solid #94A3B8;
        color: #1E293B !important;
    }}

    /* Recommendation cards, evidence & assumptions */
    .cia-card {{
        border: 1px solid #CBD5E1;
        border-left: 4px solid {theme.accent_hex};
        border-radius: 0.65rem;
        padding: 1rem 1.1rem;
        margin-bottom: 0.9rem;
        background: #FFFFFF;
        color: #0F172A;
    }}
    .cia-area-badge {{
        display: inline-block;
        padding: 0.15rem 0.55rem;
        border-radius: 0.35rem;
        background: {theme.soft_bg_hex};
        color: {theme.accent_hex} !important;
        border: 1px solid {theme.accent_hex}55;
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
        color: #78350F !important;
        border: 1px solid #D97706;
        font-size: 0.75rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.04em;
    }}
    .cia-evidence-box {{
        background: #F8FAFC;
        border: 1px solid #CBD5E1;
        border-radius: 0.5rem;
        padding: 0.7rem 0.9rem;
        margin-top: 0.6rem;
        font-size: 0.9rem;
        color: #0F172A !important;
    }}
    .cia-evidence-box li,
    .cia-evidence-box strong,
    .cia-evidence-box code {{
        color: #0F172A !important;
    }}
    .cia-assumption-box {{
        background: #FFFBEB;
        border: 1px solid #D97706;
        border-radius: 0.5rem;
        padding: 0.7rem 0.9rem;
        margin-top: 0.5rem;
        font-size: 0.9rem;
        color: #451A03 !important;
    }}
    .cia-assumption-box li,
    .cia-assumption-box strong {{
        color: #451A03 !important;
    }}
    </style>
    """
