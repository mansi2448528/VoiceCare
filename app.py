"""
VoiceCare - AI-Powered Customer Feedback Intelligence Platform

Single-page Streamlit app (3 sections) styled to match the provided Stitch design.
"""

from __future__ import annotations

import os
from datetime import datetime

import streamlit as st
from dotenv import load_dotenv

from src.pages import render_dashboard, render_reports_approval, render_reviews
from src.ui import inject_css

load_dotenv()


def init_state() -> None:
    defaults = {
        "reviews_df": None,
        "analysis": None,
        "pulse_text": "",
        "fee_text": "",
        "source_name": "",
        "data_notice": "",
        "publish_result": None,
        "last_analysis_time": None,
        "activity_log": [],
        "workspace_name": "Acme Health Inc.",
        "approver_name": "",
        "gp_app_id": "com.openai.chatgpt",
        "gp_country": "us",
        "confirm_publish": False,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _dataset_status() -> tuple[str, str]:
    df = st.session_state.get("reviews_df")
    analysis = st.session_state.get("analysis")
    if analysis:
        return "Analyzed", "green"
    if df is not None and len(df) > 0:
        return "Loaded", "amber"
    return "No data", "gray"


def render_sidebar() -> None:
    with st.sidebar:
        st.markdown(
            """
            <div class="brand">
                <div class="brand-mark">VC</div>
                <div>
                    <div class="brand-name">VoiceCare</div>
                    <div class="brand-sub">Feedback Intelligence</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div class="side-label">Workspace</div>', unsafe_allow_html=True)
        workspace = st.selectbox(
            "Workspace",
            options=["Acme Health Inc.", "VoiceCare Workspace"],
            index=0,
            label_visibility="collapsed",
        )
        st.session_state["workspace_name"] = workspace

        st.markdown('<div style="height:10px"></div>', unsafe_allow_html=True)
        st.markdown('<div class="side-label">Dataset status</div>', unsafe_allow_html=True)
        status_label, tone = _dataset_status()
        tone_map = {"green": ("badge-green", "●"), "amber": ("badge-amber", "●"), "gray": ("badge-gray", "●")}
        badge_cls, dot = tone_map.get(tone, ("badge-gray", "●"))
        source = st.session_state.get("source_name") or "No dataset loaded"
        st.markdown(
            f"""
            <div class="side-box">
                <div style="margin-bottom:8px;"><span class="badge {badge_cls}">{dot} {status_label}</span></div>
                <div class="note"><strong style="color:#0F172A;">Source:</strong> {source}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
        st.markdown('<div class="side-label">Data transparency</div>', unsafe_allow_html=True)
        src = str(st.session_state.get("source_name", "")).lower()
        if "demonstration" in src:
            data_note = "Demo dataset loaded (sample data, not genuine customer reviews)"
            note_color = "#7C3AED"
        elif st.session_state.get("source_name"):
            data_note = "Real/user-provided dataset loaded"
            note_color = "#059669"
        else:
            data_note = "No dataset loaded"
            note_color = "#64748B"
        st.markdown(
            f"""
            <div class="note" style="display:flex;flex-direction:column;gap:8px;">
                <div style="color:{note_color};font-weight:600;">• {data_note}</div>
                <div>• Human approval required before publishing</div>
                <div>• No automatic email sending</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
        webhook = "Configured" if os.getenv("MAKE_WEBHOOK_URL", "").strip() else "Not configured"
        st.markdown(f'<div class="note"><strong style="color:#0F172A;">Webhook:</strong> {webhook}</div>', unsafe_allow_html=True)

        st.markdown("<div style='height:18px;'></div>", unsafe_allow_html=True)
        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
        st.markdown(
            """
            <div class="profile">
                <div class="avatar">AR</div>
                <div>
                    <div class="profile-name">Alex Rivera</div>
                    <div class="profile-role">Product Ops</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def main() -> None:
    st.set_page_config(page_title="VoiceCare", page_icon="VC", layout="wide", initial_sidebar_state="expanded")
    inject_css()
    init_state()
    render_sidebar()

    source_label = "Demo Data" if "demonstration" in str(st.session_state.get("source_name", "")).lower() else ("User Data" if st.session_state.get("source_name") else "No Data")
    source_color = "#7C3AED" if source_label == "Demo Data" else ("#059669" if source_label == "User Data" else "#64748B")
    st.markdown(
        f"""
        <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:8px;">
            <div></div>
            <div style="display:flex;align-items:center;gap:8px;background:rgba(255,255,255,0.56);border:1px solid rgba(255,255,255,0.75);padding:8px 12px;border-radius:12px;backdrop-filter:blur(10px);">
                <span style="font-size:0.78rem;color:#475569;font-weight:500;">Data source:</span>
                <span style="font-size:0.78rem;color:{source_color};font-weight:700;">{source_label}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tabs = st.tabs(["Dashboard", "Reviews", "Reports & Approval"])
    with tabs[0]:
        render_dashboard()
    with tabs[1]:
        render_reviews()
    with tabs[2]:
        render_reports_approval()


if __name__ == "__main__":
    main()
