"""
ui.py

Shared UI helpers and styling for the VoiceCare Streamlit app.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st


def inject_css() -> None:
    """Inject global CSS for a clean SaaS look."""
    st.markdown(
        """
        <style>
        :root {
            --bg: #f4f6fa;
            --surface: #ffffff;
            --surface-alt: #fbfcfe;
            --border: #e3e8ef;
            --border-strong: #cfd8e3;
            --text: #16233b;
            --muted: #5d6b7d;
            --navy: #14284a;
            --primary: #2f5ea8;
            --primary-soft: #edf3fb;
            --purple: #5b5bd6;
            --purple-soft: #f1f1fc;
            --teal: #1f8f8b;
            --teal-soft: #ebf8f7;
            --danger: #d45b55;
            --danger-soft: #fdeeed;
            --shadow: 0 1px 2px rgba(16,24,40,0.04), 0 6px 16px rgba(16,24,40,0.04);
            --radius: 14px;
        }
        .stApp { background: var(--bg); color: var(--text); }
        .block-container { padding-top: 1rem; padding-bottom: 2.5rem; max-width: 1460px; }
        [data-testid="stSidebar"] { background: #fbfcfe; border-right: 1px solid var(--border); }
        [data-testid="stSidebar"] .block-container { padding-top: 1.1rem; }

        h1, h2, h3 { color: var(--text); letter-spacing: -0.02em; }
        p, li, label, .stMarkdown { color: var(--text); }
        .muted { color: var(--muted); font-size: 0.92rem; }
        .small { color: var(--muted); font-size: 0.8rem; line-height: 1.45; }

        /* Top hero */
        .app-hero {
            background: linear-gradient(135deg, #14284a 0%, #244a86 55%, #4e5bcf 100%);
            border-radius: 18px;
            padding: 28px 30px;
            color: white;
            margin-bottom: 18px;
            box-shadow: 0 10px 28px rgba(20, 40, 74, 0.18);
        }
        .app-eyebrow { font-size: 0.78rem; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase; color: rgba(255,255,255,0.78); margin-bottom: 8px; }
        .app-title { font-size: 2rem; font-weight: 750; line-height: 1.15; margin-bottom: 8px; color: #fff; }
        .app-subtitle { font-size: 0.96rem; color: rgba(255,255,255,0.86); max-width: 760px; }

        /* Tabs as top horizontal navigation */
        .stTabs [data-baseweb="tab-list"] {
            gap: 8px;
            background: #ffffff;
            padding: 8px;
            border: 1px solid var(--border);
            border-radius: 12px;
            box-shadow: var(--shadow);
        }
        .stTabs [data-baseweb="tab"] {
            height: 44px;
            border-radius: 8px;
            padding: 0 16px;
            color: var(--muted);
            font-weight: 600;
            font-size: 0.9rem;
            background: transparent;
        }
        .stTabs [aria-selected="true"] {
            background: var(--primary-soft) !important;
            color: var(--primary) !important;
        }
        .stTabs [data-baseweb="tab-highlight"] { display: none; }
        .stTabs [data-baseweb="tab-border"] { display: none; }

        /* Cards */
        .vc-card {
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: var(--radius);
            padding: 22px;
            box-shadow: var(--shadow);
        }
        .vc-card-sm {
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: var(--radius);
            padding: 18px 20px;
            box-shadow: var(--shadow);
        }
        .vc-kpi-label { color: var(--muted); font-size: 0.82rem; font-weight: 600; margin-bottom: 8px; text-transform: uppercase; letter-spacing: 0.03em; }
        .vc-kpi-value { color: var(--navy); font-size: 2rem; font-weight: 750; line-height: 1.1; margin-bottom: 6px; }
        .vc-kpi-meta { color: var(--muted); font-size: 0.78rem; }

        .vc-badge {
            display: inline-block;
            padding: 4px 10px;
            border-radius: 999px;
            font-size: 0.73rem;
            font-weight: 700;
            border: 1px solid transparent;
        }
        .badge-green { background: #edf8f2; color: #1f7a4d; border-color: #d7efe1; }
        .badge-red { background: var(--danger-soft); color: #b54a43; border-color: #f6d9d7; }
        .badge-blue { background: var(--primary-soft); color: var(--primary); border-color: #d8e7f6; }
        .badge-gray { background: #f3f5f8; color: #5f6f82; border-color: #e5e9ef; }
        .badge-amber { background: #fff8e8; color: #9a6700; border-color: #f3e3b2; }

        .section-title { font-size: 1.02rem; font-weight: 700; color: var(--text); margin: 0 0 4px 0; }
        .section-sub { color: var(--muted); font-size: 0.86rem; margin: 0 0 16px 0; }

        /* Section/page header inside tabs */
        .page-header { margin: 8px 0 20px 0; padding-bottom: 16px; border-bottom: 1px solid var(--border); }
        .breadcrumb { color: #6a62c9; font-size: 0.76rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; margin-bottom: 8px; }
        .page-title { font-size: 2rem; font-weight: 750; color: var(--navy); margin: 0; line-height: 1.15; letter-spacing: -0.02em; }
        .page-desc { color: var(--muted); font-size: 0.96rem; margin-top: 8px; max-width: 820px; }

        /* Buttons */
        .stButton > button {
            border-radius: 10px;
            font-weight: 600;
            border: 1px solid var(--border-strong);
            background: white;
            color: var(--text);
            box-shadow: none;
            min-height: 42px;
        }
        .stButton > button:hover { border-color: #9fb3cc; background: #f9fbfd; }
        .stButton > button[kind="primary"] {
            background: linear-gradient(135deg, #2f5ea8 0%, #4a59c9 100%);
            color: white;
            border: 0;
        }
        .stButton > button[kind="primary"]:hover { filter: brightness(0.97); }

        [data-testid="stDataFrame"] { border: 1px solid var(--border); border-radius: 10px; overflow: hidden; }

        /* Fix readable text in text areas/editors (light theme) */
        [data-testid="stTextArea"] textarea {
            background-color: #ffffff !important;
            color: #16233b !important;
            -webkit-text-fill-color: #16233b !important;
            caret-color: #16233b !important;
        }
        [data-testid="stTextInput"] input {
            background-color: #ffffff !important;
            color: #16233b !important;
            -webkit-text-fill-color: #16233b !important;
        }

        .empty-state {
            background: #fbfcfe;
            border: 1px dashed #cfd9e6;
            border-radius: var(--radius);
            padding: 36px 24px;
            text-align: center;
        }
        .empty-title { color: var(--text); font-weight: 700; font-size: 1.02rem; margin-bottom: 6px; }
        .empty-desc { color: var(--muted); font-size: 0.9rem; max-width: 560px; margin: 0 auto; }

        /* Sidebar brand/profile */
        .brand { display: flex; gap: 12px; align-items: center; padding: 8px 4px 18px 4px; margin-bottom: 10px; border-bottom: 1px solid var(--border); }
        .brand-mark {
            width: 40px; height: 40px; border-radius: 12px;
            background: linear-gradient(135deg, #244a86 0%, #5b5bd6 100%);
            color: white; display: flex; align-items: center; justify-content: center;
            font-weight: 800; font-size: 0.9rem; box-shadow: 0 6px 14px rgba(47,94,168,0.22);
        }
        .brand-name { font-size: 1.2rem; font-weight: 800; color: var(--navy); letter-spacing: -0.02em; }
        .brand-sub { font-size: 0.76rem; color: var(--muted); margin-top: 2px; }
        .sidebar-label { font-size: 0.72rem; font-weight: 700; color: #6b7788; text-transform: uppercase; letter-spacing: 0.06em; margin-bottom: 6px; }
        .sidebar-status { background: #f6f8fb; border: 1px solid var(--border); border-radius: 12px; padding: 12px; }

        .profile-card { display: flex; gap: 10px; align-items: center; padding: 8px 2px 10px 2px; }
        .profile-avatar { width: 36px; height: 36px; border-radius: 10px; background: #eaf0f8; color: #2f5ea8; display:flex; align-items:center; justify-content:center; font-weight:700; font-size:0.78rem; }
        .profile-name { font-size: 0.86rem; font-weight: 700; color: var(--text); }
        .profile-role { font-size: 0.74rem; color: var(--muted); }

        .status-row { display: flex; gap: 18px; flex-wrap: wrap; margin-top: 10px; }
        .status-item { font-size: 0.82rem; color: var(--muted); }
        .status-item strong { color: var(--text); font-weight: 600; }

        .quote-card {
            background: var(--surface);
            border: 1px solid var(--border);
            border-left: 4px solid #6a86d8;
            border-radius: 0 10px 10px 0;
            padding: 14px 16px;
            margin-bottom: 10px;
        }
        .quote-text { color: var(--text); font-size: 0.92rem; line-height: 1.55; }
        .quote-meta { color: var(--muted); font-size: 0.76rem; margin-top: 8px; }

        .vc-divider { height: 1px; background: var(--border); margin: 18px 0; }

        /* Metrics */
        [data-testid="stMetric"] {
            background: white;
            border: 1px solid var(--border);
            border-radius: 12px;
            padding: 14px 16px;
            box-shadow: var(--shadow);
        }
        [data-testid="stMetricLabel"] { color: var(--muted); font-weight: 600; }
        [data-testid="stMetricValue"] { color: var(--navy); }

        #MainMenu { visibility: hidden; }
        footer { visibility: hidden; }
        header[data-testid="stHeader"] { background: transparent; }

        @media (max-width: 768px) {
            .block-container { padding-left: 0.8rem; padding-right: 0.8rem; }
            .app-title { font-size: 1.55rem; }
            .page-title { font-size: 1.55rem; }
            .vc-kpi-value { font-size: 1.6rem; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def page_header(breadcrumb: str, title: str, description: str = "") -> None:
    """Render a consistent section header."""
    desc_html = f'<div class="page-desc">{description}</div>' if description else ""
    st.markdown(
        f"""
        <div class="page-header">
            <div class="breadcrumb">{breadcrumb}</div>
            <div class="page-title">{title}</div>
            {desc_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def kpi_card(label: str, value: str, meta: str = "") -> str:
    """Return HTML for a KPI card."""
    meta_html = f'<div class="vc-kpi-meta">{meta}</div>' if meta else ""
    return f"""
    <div class="vc-card-sm">
        <div class="vc-kpi-label">{label}</div>
        <div class="vc-kpi-value">{value}</div>
        {meta_html}
    </div>
    """


def empty_state(title: str, description: str) -> None:
    """Render an empty state block."""
    st.markdown(
        f"""
        <div class="empty-state">
            <div class="empty-title">{title}</div>
            <div class="empty-desc">{description}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def status_badge(text: str, tone: str = "gray") -> str:
    """Return a small badge HTML."""
    tone_class = {
        "green": "badge-green",
        "red": "badge-red",
        "blue": "badge-blue",
        "gray": "badge-gray",
        "amber": "badge-amber",
    }.get(tone, "badge-gray")
    return f'<span class="vc-badge {tone_class}">{text}</span>'


def sentiment_badge(sentiment: str) -> str:
    """Badge for sentiment labels."""
    s = (sentiment or "").lower()
    if s == "positive":
        return status_badge("Positive", "green")
    if s == "negative":
        return status_badge("Negative", "red")
    return status_badge("Neutral", "gray")


def format_time(ts: datetime | None) -> str:
    """Format a timestamp for display."""
    if not ts:
        return "Not yet run"
    return ts.strftime("%b %d, %Y %I:%M %p")


def df_to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Convert dataframe to CSV bytes for download."""
    return df.to_csv(index=False).encode("utf-8")


def safe_int(value, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return default
