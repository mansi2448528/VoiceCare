"""
ui.py

Shared UI helpers and styling for VoiceCare.
Stitch-inspired light glassmorphism theme. Styles Streamlit native widgets.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st


def inject_css() -> None:
    """Inject global CSS (light theme, widget overrides)."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

        :root {
            --bg: #EEF2FF;
            --surface: rgba(255,255,255,0.78);
            --surface-solid: #ffffff;
            --text: #0F172A;
            --muted: #475569;
            --muted-2: #64748B;
            --blue: #2563EB;
            --violet: #7C3AED;
            --border: rgba(255,255,255,0.9);
            --border-soft: #D9E2EF;
            --shadow: 0 8px 28px rgba(37, 99, 235, 0.08), inset 0 1px 0 rgba(255,255,255,0.9);
        }

        html, body, [class*="css"], .stApp, [data-testid="stAppViewContainer"] {
            font-family: 'Inter', sans-serif !important;
            color: var(--text);
        }
        .stApp,
        [data-testid="stAppViewContainer"] {
            background-color: #EEF2FF !important;
            background-image:
                radial-gradient(at 8% 12%, rgba(96, 165, 250, 0.28) 0px, transparent 48%),
                radial-gradient(at 88% 10%, rgba(192, 132, 252, 0.24) 0px, transparent 45%),
                radial-gradient(at 78% 82%, rgba(244, 114, 182, 0.18) 0px, transparent 50%),
                radial-gradient(at 18% 85%, rgba(52, 211, 153, 0.20) 0px, transparent 48%) !important;
        }
        [data-testid="stHeader"] { background: transparent !important; }
        [data-testid="stBottom"] { background: transparent !important; }
        .block-container { padding-top: 1rem; padding-bottom: 2rem; max-width: 1400px; }

        /* Sidebar */
        [data-testid="stSidebar"] {
            background: rgba(248,251,255,0.92) !important;
            backdrop-filter: blur(14px);
            -webkit-backdrop-filter: blur(14px);
            border-right: 1px solid rgba(255,255,255,0.9);
        }
        [data-testid="stSidebar"] * { color: var(--text); }
        [data-testid="stSidebar"] .block-container { padding-top: 1.2rem; }

        h1, h2, h3, h4 { color: #0F172A !important; letter-spacing: -0.02em; font-family: 'Inter', sans-serif !important; }
        p, label, .stMarkdown, li, span, div { color: inherit; }
        .stCaption, [data-testid="stCaptionContainer"] * { color: #475569 !important; }

        /* Tabs (navigation) */
        .stTabs [data-baseweb="tab-list"] {
            gap: 6px;
            background: rgba(255,255,255,0.72);
            padding: 6px;
            border-radius: 14px;
            border: 1px solid rgba(255,255,255,0.85);
            box-shadow: 0 4px 16px rgba(37,99,235,0.06);
        }
        /* Inactive tabs */
        .stTabs [data-baseweb="tab"],
        .stTabs button[role="tab"],
        .stTabs button[data-baseweb="tab"] {
            height: 42px !important;
            border-radius: 10px !important;
            padding: 0 18px !important;
            color: #111827 !important;
            -webkit-text-fill-color: #111827 !important;
            font-weight: 600 !important;
            font-size: 0.92rem !important;
            background: transparent !important;
            background-color: transparent !important;
            border: none !important;
            box-shadow: none !important;
        }
        .stTabs [data-baseweb="tab"] p,
        .stTabs [data-baseweb="tab"] span,
        .stTabs [data-baseweb="tab"] div,
        .stTabs [data-baseweb="tab"] *,
        .stTabs button[role="tab"] p,
        .stTabs button[role="tab"] span,
        .stTabs button[role="tab"] div {
            color: #111827 !important;
            -webkit-text-fill-color: #111827 !important;
            font-weight: 600 !important;
        }
        /* Hover */
        .stTabs [data-baseweb="tab"]:hover,
        .stTabs button[role="tab"]:hover {
            background: #EDE9FE !important;
            background-color: #EDE9FE !important;
            color: #111827 !important;
            -webkit-text-fill-color: #111827 !important;
        }
        .stTabs [data-baseweb="tab"]:hover p,
        .stTabs [data-baseweb="tab"]:hover span,
        .stTabs [data-baseweb="tab"]:hover div,
        .stTabs [data-baseweb="tab"]:hover *,
        .stTabs button[role="tab"]:hover p,
        .stTabs button[role="tab"]:hover span,
        .stTabs button[role="tab"]:hover div {
            color: #111827 !important;
            -webkit-text-fill-color: #111827 !important;
        }
        /* Active tab */
        .stTabs [data-baseweb="tab"][aria-selected="true"],
        .stTabs button[role="tab"][aria-selected="true"] {
            background: linear-gradient(90deg, #2563EB 0%, #7C3AED 100%) !important;
            background-color: #4F46E5 !important;
            color: #111827 !important;
            -webkit-text-fill-color: #111827 !important;
            font-weight: 700 !important;
            box-shadow: 0 4px 10px rgba(37, 99, 235, 0.22) !important;
        }
        .stTabs [data-baseweb="tab"][aria-selected="true"] p,
        .stTabs [data-baseweb="tab"][aria-selected="true"] span,
        .stTabs [data-baseweb="tab"][aria-selected="true"] div,
        .stTabs [data-baseweb="tab"][aria-selected="true"] *,
        .stTabs button[role="tab"][aria-selected="true"] p,
        .stTabs button[role="tab"][aria-selected="true"] span,
        .stTabs button[role="tab"][aria-selected="true"] div {
            color: #111827 !important;
            -webkit-text-fill-color: #111827 !important;
            font-weight: 700 !important;
        }
        .stTabs [data-baseweb="tab-highlight"],
        .stTabs [data-baseweb="tab-border"] { display: none !important; }

        /* Navigation tab labels — Streamlit 1.5x+ DOM (div[role="tab"] / stTab).
           These selectors match the current tab markup so the labels are dark,
           bold and fully opaque in every state (active, inactive, hover). */
        .stTabs[data-testid="stTabs"] [role="tab"],
        .stTabs[data-testid="stTabs"] [data-testid="stTab"],
        .stTabs[data-testid="stTabs"] [role="tab"] p,
        .stTabs[data-testid="stTabs"] [role="tab"] span,
        .stTabs[data-testid="stTabs"] [role="tab"] div,
        .stTabs[data-testid="stTabs"] [role="tab"] [data-testid="stMarkdownContainer"],
        .stTabs[data-testid="stTabs"] [data-testid="stTab"] p,
        .stTabs[data-testid="stTabs"] [data-testid="stTab"] span,
        .stTabs[data-testid="stTabs"] [data-testid="stTab"] div,
        .stTabs[data-testid="stTabs"] [data-testid="stTab"] * {
            color: #111827 !important;
            -webkit-text-fill-color: #111827 !important;
            font-weight: 700 !important;
        }
        .stTabs[data-testid="stTabs"] [role="tab"],
        .stTabs[data-testid="stTabs"] [data-testid="stTab"] {
            opacity: 1 !important;
        }

        /* Glass cards (for pure-HTML blocks only) */
        .glass {
            background: rgba(255,255,255,0.78);
            backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
            border: 1px solid rgba(255,255,255,0.9);
            box-shadow: var(--shadow);
            border-radius: 20px;
            padding: 22px;
        }
        .glass-subtle {
            background: rgba(255,255,255,0.6);
            border: 1px solid rgba(255,255,255,0.8);
            border-radius: 16px; padding: 16px;
        }
        .kpi-label { font-size: 0.75rem; font-weight: 600; color: #475569; margin-bottom: 8px; }
        .kpi-value { font-size: 2rem; font-weight: 800; color: #0F172A; line-height: 1.1; }
        .kpi-meta { font-size: 0.75rem; color: #64748B; margin-top: 6px; }
        .kpi-icon { width: 34px; height: 34px; border-radius: 10px; display:flex; align-items:center; justify-content:center; font-size: 14px; font-weight: 700; }
        .section-kicker { font-size: 0.72rem; font-weight: 700; color: #7C3AED; text-transform: uppercase; letter-spacing: .06em; margin-bottom: 6px; }
        .section-title { font-size: 1.85rem; font-weight: 800; color: #0F172A; margin: 0; line-height: 1.15; }
        .section-sub { font-size: 0.94rem; color: #475569; margin-top: 6px; }
        .card-title { font-size: 1rem; font-weight: 700; color: #0F172A; margin-bottom: 4px; }
        .card-sub { font-size: 0.8rem; color: #64748B; margin-bottom: 14px; }
        .badge { display:inline-flex; align-items:center; gap:6px; padding: 5px 10px; border-radius: 999px; font-size: 0.72rem; font-weight: 700; }
        .badge-green { background:#D1FAE5; color:#065F46; }
        .badge-amber { background:#FEF3C7; color:#92400E; }
        .badge-red { background:#FFE4E6; color:#9F1239; }
        .badge-blue { background:#DBEAFE; color:#1D4ED8; }
        .badge-violet { background:#EDE9FE; color:#7C3AED; }
        .badge-gray { background:#F1F5F9; color:#475569; }

        /* Buttons */
        .stButton > button,
        .stDownloadButton > button {
            border-radius: 12px !important;
            font-weight: 600 !important;
            border: 1px solid #D9E2EF !important;
            background: #FFFFFF !important;
            color: #0F172A !important;
            min-height: 42px;
            box-shadow: none !important;
        }
        .stButton > button:hover,
        .stDownloadButton > button:hover {
            border-color: #B9C7DA !important;
            background: #F8FAFC !important;
            color: #0F172A !important;
        }
        .stButton > button[kind="primary"],
        .stDownloadButton > button[kind="primary"] {
            background: linear-gradient(90deg, #2563EB 0%, #7C3AED 100%) !important;
            color: #FFFFFF !important;
            border: 0 !important;
            box-shadow: 0 8px 18px rgba(37,99,235,0.18) !important;
        }
        .stButton > button[kind="primary"] p,
        .stButton > button[kind="primary"] span,
        .stButton > button[kind="primary"] div { color: #FFFFFF !important; }
        .stButton > button:disabled {
            opacity: 0.55 !important; cursor: not-allowed !important;
        }

        /* Approve & Publish / Confirm publish labels: dark + bold so they stay
           readable even in the disabled state (the faded primary button would
           otherwise show white text on a pale gradient). The st-key-* class is
           placed on the stElementContainer ancestor. */
        [data-testid="stElementContainer"].st-key-approve_publish .stButton > button,
        [data-testid="stElementContainer"].st-key-approve_publish .stButton > button p,
        [data-testid="stElementContainer"].st-key-approve_publish .stButton > button span,
        [data-testid="stElementContainer"].st-key-approve_publish .stButton > button div,
        [data-testid="stElementContainer"].st-key-confirm_publish_button .stButton > button,
        [data-testid="stElementContainer"].st-key-confirm_publish_button .stButton > button p,
        [data-testid="stElementContainer"].st-key-confirm_publish_button .stButton > button span,
        [data-testid="stElementContainer"].st-key-confirm_publish_button .stButton > button div {
            color: #111827 !important;
            -webkit-text-fill-color: #111827 !important;
            font-weight: 800 !important;
        }
        [data-testid="stElementContainer"].st-key-approve_publish .stButton > button:disabled,
        [data-testid="stElementContainer"].st-key-confirm_publish_button .stButton > button:disabled {
            opacity: 1 !important;
        }

        /* Text inputs / text areas */
        [data-testid="stTextInput"] input,
        [data-testid="stTextArea"] textarea,
        [data-testid="stNumberInput"] input,
        [data-testid="stDateInput"] input {
            background: #FFFFFF !important;
            color: #0F172A !important;
            -webkit-text-fill-color: #0F172A !important;
            border: 1px solid #D9E2EF !important;
            border-radius: 12px !important;
        }
        [data-testid="stTextInput"] > div > div,
        [data-testid="stNumberInput"] > div > div,
        [data-testid="stDateInput"] > div > div,
        [data-testid="stTextArea"] > div > div {
            background: #FFFFFF !important;
            color: #0F172A !important;
            border-color: #D9E2EF !important;
            border-radius: 12px !important;
        }
        [data-testid="stTextInput"] input::placeholder,
        [data-testid="stTextArea"] textarea::placeholder { color: #94A3B8 !important; -webkit-text-fill-color: #94A3B8 !important; }

        /* Selectbox / multiselect (BaseWeb) - main + sidebar */
        [data-testid="stSelectbox"] div[data-baseweb="select"] > div,
        [data-testid="stMultiSelect"] div[data-baseweb="select"] > div,
        [data-testid="stSelectbox"] div[data-baseweb="base-input"],
        [data-testid="stMultiSelect"] div[data-baseweb="base-input"] {
            background-color: #FFFFFF !important;
            background: #FFFFFF !important;
            color: #0F172A !important;
            border: 1px solid #D9E2EF !important;
            border-radius: 12px !important;
            min-height: 42px;
        }
        [data-testid="stSelectbox"] div[data-baseweb="select"] *,
        [data-testid="stMultiSelect"] div[data-baseweb="select"] *,
        [data-testid="stSelectbox"] [data-baseweb="select"] input,
        [data-testid="stMultiSelect"] [data-baseweb="select"] input {
            color: #0F172A !important;
            -webkit-text-fill-color: #0F172A !important;
            background: transparent !important;
        }
        [data-testid="stSelectbox"] div[data-baseweb="select"] svg,
        [data-testid="stMultiSelect"] div[data-baseweb="select"] svg {
            fill: #475569 !important;
            color: #475569 !important;
        }
        /* Dropdown popover/menu */
        div[data-baseweb="popover"],
        div[data-baseweb="popover"] > div,
        div[data-baseweb="menu"],
        ul[role="listbox"] {
            background: #FFFFFF !important;
            color: #0F172A !important;
            border: 1px solid #D9E2EF !important;
        }
        li[role="option"] {
            background: #FFFFFF !important;
            color: #0F172A !important;
        }
        li[role="option"] * { color: #0F172A !important; }
        li[role="option"]:hover,
        li[role="option"][aria-selected="true"] {
            background: #EEF4FF !important;
            color: #0F172A !important;
        }

        /* File uploader */
        [data-testid="stFileUploader"] section,
        [data-testid="stFileUploaderDropzone"] {
            background: #FFFFFF !important;
            color: #0F172A !important;
            border: 1px dashed #B9C7DA !important;
            border-radius: 14px !important;
        }
        [data-testid="stFileUploader"] section * ,
        [data-testid="stFileUploaderDropzone"] * {
            color: #334155 !important;
        }
        [data-testid="stFileUploader"] button {
            background: #FFFFFF !important;
            color: #2563EB !important;
            border: 1px solid #D9E2EF !important;
        }
        [data-testid="stFileUploader"] small { color: #64748B !important; }

        /* Dataframe */
        [data-testid="stDataFrame"] {
            border: 1px solid #D9E2EF !important;
            border-radius: 14px !important;
            overflow: hidden;
            background: #FFFFFF !important;
        }
        [data-testid="stDataFrame"] * { color: #0F172A; }
        [data-testid="stDataFrameResizable"] { background: #FFFFFF !important; }

        /* Alerts / info / success / warning */
        [data-testid="stAlert"] { border-radius: 12px !important; }

        /* Metrics */
        [data-testid="stMetric"] {
            background: rgba(255,255,255,0.78);
            border: 1px solid rgba(255,255,255,0.9);
            border-radius: 16px; padding: 14px 16px; box-shadow: var(--shadow);
        }
        [data-testid="stMetricLabel"] p { color: #475569 !important; font-weight: 600; }
        [data-testid="stMetricValue"] { color: #0F172A !important; }

        /* Expander */
        details { background: #FFFFFF !important; border: 1px solid #D9E2EF !important; border-radius: 12px !important; }
        details summary, details summary * { color: #0F172A !important; }

        /* Sidebar brand/profile */
        .brand { display:flex; gap:12px; align-items:center; padding: 4px 2px 18px 2px; border-bottom: 1px solid rgba(37,99,235,0.10); margin-bottom: 14px; }
        .brand-mark { width:42px; height:42px; border-radius:14px; background: linear-gradient(135deg, #2563EB, #7C3AED, #DB2777); color:white; display:flex; align-items:center; justify-content:center; font-weight:800; box-shadow: 0 8px 18px rgba(124,58,237,0.25); }
        .brand-name { font-size: 1.1rem; font-weight: 800; color: #0F172A; }
        .brand-sub { font-size: 0.74rem; color: #7C3AED; font-weight: 600; }
        .side-label { font-size: 0.68rem; font-weight: 700; color: #64748B; text-transform: uppercase; letter-spacing: .06em; margin-bottom: 6px; }
        .side-box { background: rgba(255,255,255,0.7); border: 1px solid rgba(255,255,255,0.85); border-radius: 16px; padding: 14px; }
        .profile { display:flex; gap:10px; align-items:center; padding: 10px 2px; }
        .avatar { width:36px; height:36px; border-radius:999px; background: linear-gradient(135deg,#2563EB,#7C3AED); color:white; display:flex; align-items:center; justify-content:center; font-size:0.75rem; font-weight:700; }
        .profile-name { font-size:0.86rem; font-weight:700; color:#0F172A; }
        .profile-role { font-size:0.74rem; color:#64748B; }
        .note { font-size: 0.78rem; color: #475569; }
        .divider { height:1px; background: rgba(37,99,235,0.10); margin: 16px 0; }

        /* Hide Streamlit chrome */
        #MainMenu { visibility: hidden; }
        footer { visibility: hidden; }

        @media (max-width: 768px) {
            .section-title { font-size: 1.5rem; }
            .kpi-value { font-size: 1.6rem; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def page_header(kicker: str, title: str, description: str = "") -> None:
    desc = f'<div class="section-sub">{description}</div>' if description else ""
    st.markdown(
        f"""<div style="margin-bottom:18px;">
            <div class="section-kicker">{kicker}</div>
            <div class="section-title">{title}</div>
            {desc}
        </div>""",
        unsafe_allow_html=True,
    )


def kpi_card(label: str, value: str, meta: str = "", color: str = "#2563EB", bg: str = "#DBEAFE") -> str:
    return f"""
    <div class="glass" style="padding:20px;">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;">
            <div class="kpi-label">{label}</div>
            <div class="kpi-icon" style="background:{bg};color:{color};">●</div>
        </div>
        <div class="kpi-value">{value}</div>
        <div class="kpi-meta">{meta}</div>
    </div>
    """


def badge(text: str, tone: str = "gray") -> str:
    cls = {
        "green": "badge-green", "amber": "badge-amber", "red": "badge-red",
        "blue": "badge-blue", "violet": "badge-violet", "gray": "badge-gray",
    }.get(tone, "badge-gray")
    return f'<span class="badge {cls}">{text}</span>'


def empty_state(title: str, description: str) -> None:
    st.markdown(
        f"""<div class="glass-subtle" style="text-align:center; padding:28px 20px;">
            <div style="font-weight:700; color:#0F172A; margin-bottom:6px;">{title}</div>
            <div style="font-size:0.88rem; color:#64748B;">{description}</div>
        </div>""",
        unsafe_allow_html=True,
    )


def format_time(ts: datetime | None) -> str:
    if not ts:
        return "Not analyzed yet"
    return ts.strftime("%b %d, %Y %I:%M %p")


def df_to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")
