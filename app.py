"""
VoiceCare - AI-Powered Customer Feedback Intelligence Platform

Single-page SaaS application.
"""

from __future__ import annotations

import os
from datetime import datetime

import streamlit as st
from dotenv import load_dotenv

from src.pages import (
    render_approval_center,
    render_customer_insights,
    render_fee_explainer,
    render_overview,
    render_review_intelligence,
    render_weekly_pulse,
)
from src.ui import inject_css

load_dotenv()


def init_state() -> None:
    """Initialize session state with safe defaults."""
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
        "workspace_name": "VoiceCare Workspace",
        "approver_name": "Human reviewer",
        "gp_app_id": "com.openai.chatgpt",
        "gp_country": "us",
        "confirm_publish": False,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _dataset_status() -> tuple[str, str]:
    """Return (label, tone) for dataset status."""
    df = st.session_state.get("reviews_df")
    analysis = st.session_state.get("analysis")
    if analysis:
        return "Analyzed", "green"
    if df is not None and len(df) > 0:
        return "Loaded", "blue"
    return "No dataset", "gray"


def render_sidebar() -> None:
    """Minimal sidebar: branding, workspace, dataset status, settings, profile."""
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

        st.markdown('<div class="sidebar-label">Workspace</div>', unsafe_allow_html=True)
        workspace = st.selectbox(
            "Workspace",
            options=["VoiceCare Workspace", "Product Operations"],
            index=0,
            label_visibility="collapsed",
        )
        st.session_state["workspace_name"] = workspace

        st.markdown('<div class="sidebar-label" style="margin-top:14px;">Dataset status</div>', unsafe_allow_html=True)
        status_label, tone = _dataset_status()
        tone_color = {"green": "#1f7a4d", "blue": "#1f4f82", "gray": "#5f6f82"}.get(tone, "#5f6f82")
        tone_bg = {"green": "#edf8f2", "blue": "#eaf2fa", "gray": "#f3f5f8"}.get(tone, "#f3f5f8")
        source = st.session_state.get("source_name") or "No dataset loaded"
        last = st.session_state.get("last_analysis_time")
        last_text = last.strftime("%b %d, %Y %I:%M %p") if last else "Not analyzed yet"
        st.markdown(
            f"""
            <div class="sidebar-status">
                <div style="margin-bottom:8px;"><span class="vc-badge" style="background:{tone_bg};color:{tone_color};border:1px solid rgba(0,0,0,0.04);">{status_label}</span></div>
                <div class="small" style="margin-bottom:4px;"><strong style="color:#142033;">Source:</strong> {source}</div>
                <div class="small"><strong style="color:#142033;">Last analysis:</strong> {last_text}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown('<div class="vc-divider"></div>', unsafe_allow_html=True)
        st.markdown('<div class="sidebar-label">Settings</div>', unsafe_allow_html=True)
        with st.expander("Workspace settings", expanded=False):
            st.text_input("Workspace name", value=st.session_state.get("workspace_name", "VoiceCare Workspace"), key="workspace_name_input")
            st.session_state["workspace_name"] = st.session_state.get("workspace_name_input", workspace)
            webhook = "Configured" if os.getenv("MAKE_WEBHOOK_URL", "").strip() else "Not configured"
            openai = "Configured" if os.getenv("OPENAI_API_KEY", "").strip() else "Not configured"
            st.caption(f"Make webhook: {webhook}")
            st.caption(f"OpenAI (optional): {openai}")
            st.caption(f"Approver: {st.session_state.get('approver_name', 'Human reviewer')}")

        # Push profile to bottom feel
        st.markdown("<div style='height:18px;'></div>", unsafe_allow_html=True)
        st.markdown('<div class="vc-divider"></div>', unsafe_allow_html=True)
        st.markdown(
            f"""
            <div class="profile-card">
                <div class="profile-avatar">AM</div>
                <div>
                    <div class="profile-name">{st.session_state.get('approver_name','Human reviewer')}</div>
                    <div class="profile-role">Product Operations</div>
                </div>
            </div>
            <div class="small" style="padding:0 2px;">{st.session_state.get('workspace_name','VoiceCare Workspace')}</div>
            """,
            unsafe_allow_html=True,
        )


def main() -> None:
    st.set_page_config(
        page_title="VoiceCare",
        page_icon="VC",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_css()
    init_state()
    render_sidebar()

    # Top app header
    st.markdown(
        """
        <div class="app-hero">
            <div>
                <div class="app-eyebrow">VoiceCare Platform</div>
                <div class="app-title">Customer Feedback Intelligence</div>
                <div class="app-subtitle">Analyze reviews, surface billing confusion, and publish approved product insights from one workspace.</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Top horizontal navigation (tabs on the same page)
    tabs = st.tabs([
        "Overview",
        "Review Intelligence",
        "Customer Insights",
        "Weekly Product Pulse",
        "Fee Explainer",
        "Approval & Publishing",
    ])

    with tabs[0]:
        render_overview()
    with tabs[1]:
        render_review_intelligence()
    with tabs[2]:
        render_customer_insights()
    with tabs[3]:
        render_weekly_pulse()
    with tabs[4]:
        render_fee_explainer()
    with tabs[5]:
        render_approval_center()


if __name__ == "__main__":
    main()
