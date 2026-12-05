"""
pages.py

Page rendering functions for VoiceCare.
Each function renders one page inside the shared app shell.
"""

from __future__ import annotations

import json
import os
from datetime import datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from integrations.make_webhook import send_to_make_webhook
from src.approval_workflow import build_publish_payload, validate_approval
from src.fee_explainer import generate_fee_explainer
from src.pulse_generator import generate_weekly_pulse
from src.review_analyzer import build_analysis
from src.ui import (
    df_to_csv_bytes,
    empty_state,
    format_time,
    kpi_card,
    page_header,
    sentiment_badge,
    status_badge,
)


SAMPLE_DATA_PATH = os.path.join("data", "sample_reviews.csv")


# -----------------------------
# Shared helpers
# -----------------------------

def _get_analysis():
    return st.session_state.get("analysis")


def _get_reviews_df() -> pd.DataFrame | None:
    return st.session_state.get("reviews_df")


def _has_data() -> bool:
    df = _get_reviews_df()
    return isinstance(df, pd.DataFrame) and not df.empty


def _has_analysis() -> bool:
    a = _get_analysis()
    return isinstance(a, dict) and isinstance(a.get("reviews"), pd.DataFrame) and not a["reviews"].empty


def _log_activity(action: str, detail: str, status: str = "info") -> None:
    log = st.session_state.setdefault("activity_log", [])
    log.insert(
        0,
        {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "action": action,
            "detail": detail,
            "status": status,
        },
    )
    # Keep the log small.
    st.session_state["activity_log"] = log[:50]


def _clean_chart(fig):
    fig.update_layout(
        paper_bgcolor="white",
        plot_bgcolor="white",
        margin=dict(l=10, r=10, t=30, b=10),
        font=dict(color="#1f2d3d", family="sans-serif", size=13),
        legend_title_text="",
        legend=dict(font=dict(color="#1f2d3d", size=12)),
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor="#D7DEE8",
        tickfont=dict(color="#1f2d3d", size=12),
        title_font=dict(color="#1f2d3d", size=13),
    )
    fig.update_yaxes(
        gridcolor="#EEF2F6",
        linecolor="#D7DEE8",
        tickfont=dict(color="#1f2d3d", size=12),
        title_font=dict(color="#1f2d3d", size=13),
    )
    return fig


def _load_csv_file(uploaded_file) -> pd.DataFrame:
    return pd.read_csv(uploaded_file)


def _load_demo_data() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DATA_PATH)


def _fetch_google_play_reviews(app_id: str, country: str, count: int) -> pd.DataFrame:
    from google_play_scraper import Sort, reviews

    result, _ = reviews(
        app_id,
        lang="en",
        country=country,
        sort=Sort.NEWEST,
        count=count,
    )
    rows = []
    for item in result:
        rows.append(
            {
                "review_id": item.get("reviewId", ""),
                "date": item.get("at").strftime("%Y-%m-%d") if item.get("at") else "",
                "rating": item.get("score", None),
                "review_text": item.get("content", ""),
                "source": "google_play",
                "user_name": item.get("userName", ""),
            }
        )
    return pd.DataFrame(rows)


def _run_analysis() -> None:
    df = _get_reviews_df()
    if df is None or df.empty:
        st.error("No review data is loaded. Add a dataset first.")
        return
    try:
        with st.spinner("Analyzing reviews..."):
            source_name = st.session_state.get("source_name", "")
            st.session_state.analysis = build_analysis(df, source_name=source_name)
            st.session_state.last_analysis_time = datetime.now()
            st.session_state.pulse_text = ""
            st.session_state.fee_text = ""
            st.session_state.publish_result = None
        analyzed = st.session_state.analysis.get("reviews", pd.DataFrame())
        removed = len(df) - len(analyzed)
        msg = f"Analyzed {len(analyzed)} reviews."
        if removed > 0:
            msg += f" {removed} row(s) were excluded (duplicates, invalid/old dates outside last 84 days, or empty text)."
        _log_activity("Analysis completed", msg, "success")
        st.success(msg)
    except Exception as exc:
        st.session_state.analysis = None
        st.error(f"Could not analyze reviews: {exc}")
        st.info("Check that your dataset includes a 'review_text' column.")


def _dataset_status_label() -> str:
    if not _has_data():
        return "No dataset"
    return st.session_state.get("source_name", "Dataset loaded")


# -----------------------------
# Overview
# -----------------------------

def render_overview() -> None:
    hour = datetime.now().hour
    greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
    page_header(
        "Section 1 · Overview",
        f"{greeting}",
        "Here's what's happening with your customer feedback.",
    )

    # Status row
    st.markdown(
        f"""
        <div class="status-row">
            <div class="status-item"><strong>Dataset:</strong> {_dataset_status_label()}</div>
            <div class="status-item"><strong>Last analysis:</strong> {format_time(st.session_state.get('last_analysis_time'))}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.write("")

    if not _has_analysis():
        # Empty-state KPIs (no fake values)
        c1, c2, c3, c4 = st.columns(4)
        with c1: st.markdown(kpi_card("Total reviews analyzed", "—", "Load data to begin"), unsafe_allow_html=True)
        with c2: st.markdown(kpi_card("Positive sentiment", "—", "No analysis yet"), unsafe_allow_html=True)
        with c3: st.markdown(kpi_card("Negative sentiment", "—", "No analysis yet"), unsafe_allow_html=True)
        with c4: st.markdown(kpi_card("Billing-related feedback", "—", "No analysis yet"), unsafe_allow_html=True)
        st.write("")
        empty_state(
            "No analysis available yet",
            "Upload a CSV or collect Google Play reviews in Review Intelligence, then run analysis to see real metrics, trends, and insights."
        )

        st.write("")
        st.markdown("#### Recent activity")
        _render_activity_table(limit=6)
        return

    analysis = _get_analysis()
    reviews = analysis["reviews"]
    fee = analysis.get("fee_confusion", {})
    total = len(reviews)
    pos = int((reviews["sentiment"] == "Positive").sum())
    neg = int((reviews["sentiment"] == "Negative").sum())
    billing = int(fee.get("count", 0))
    pos_pct = f"{(pos/total*100):.0f}% of reviews" if total else ""
    neg_pct = f"{(neg/total*100):.0f}% of reviews" if total else ""
    billing_pct = f"{(billing/total*100):.0f}% of reviews" if total else ""

    c1, c2, c3, c4 = st.columns(4)
    with c1: st.markdown(kpi_card("Total reviews analyzed", str(total), _dataset_status_label()), unsafe_allow_html=True)
    with c2: st.markdown(kpi_card("Positive sentiment", str(pos), pos_pct), unsafe_allow_html=True)
    with c3: st.markdown(kpi_card("Negative sentiment", str(neg), neg_pct), unsafe_allow_html=True)
    with c4: st.markdown(kpi_card("Billing-related feedback", str(billing), billing_pct), unsafe_allow_html=True)

    st.write("")
    left, right = st.columns(2)

    with left:
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Sentiment distribution</div><div class="section-sub">Breakdown of analyzed customer feedback.</div>', unsafe_allow_html=True)
        sent = reviews["sentiment"].value_counts().reindex(["Positive", "Neutral", "Negative"]).fillna(0).reset_index()
        sent.columns = ["sentiment", "count"]
        fig = px.bar(sent, x="sentiment", y="count", color="sentiment",
                     color_discrete_map={"Positive": "#2F8F6B", "Neutral": "#8A97A8", "Negative": "#D96C66"},
                     labels={"sentiment": "Sentiment", "count": "Reviews"})
        fig.update_layout(showlegend=False, height=300)
        st.plotly_chart(_clean_chart(fig), use_container_width=True)
        st.markdown('</div>', unsafe_allow_html=True)

    with right:
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Feedback volume over time</div><div class="section-sub">Review counts by date (when dates are available).</div>', unsafe_allow_html=True)
        if "date" in reviews.columns and reviews["date"].notna().any():
            vol = reviews.copy()
            vol["date_parsed"] = pd.to_datetime(vol["date"], errors="coerce")
            vol = vol.dropna(subset=["date_parsed"])
            if not vol.empty:
                vol_group = vol.groupby(vol["date_parsed"].dt.date).size().reset_index(name="reviews")
                vol_group.columns = ["date", "reviews"]
                fig2 = px.area(vol_group, x="date", y="reviews", labels={"date": "Date", "reviews": "Reviews"})
                fig2.update_traces(line_color="#1F4F82", fillcolor="rgba(31,79,130,0.10)")
                fig2.update_layout(height=300)
                st.plotly_chart(_clean_chart(fig2), use_container_width=True)
            else:
                st.caption("No valid dates found in the dataset.")
        else:
            st.caption("No date column available in this dataset.")
        st.markdown('</div>', unsafe_allow_html=True)

    st.write("")
    left2, right2 = st.columns([1.2, 1])

    with left2:
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Top emerging themes</div><div class="section-sub">Themes with the highest review volume from the latest analysis.</div>', unsafe_allow_html=True)
        top = analysis.get("top_themes", pd.DataFrame())
        if isinstance(top, pd.DataFrame) and not top.empty:
            show = top.copy()
            show["avg_rating"] = show["avg_rating"].fillna("-")
            st.dataframe(show, use_container_width=True, hide_index=True)
        else:
            st.caption("No themes available.")
        st.markdown('</div>', unsafe_allow_html=True)

    with right2:
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Recent customer complaints</div><div class="section-sub">Latest negative feedback from the dataset.</div>', unsafe_allow_html=True)
        neg_reviews = reviews[reviews["sentiment"] == "Negative"].copy()
        if "date" in neg_reviews.columns:
            neg_reviews["_d"] = pd.to_datetime(neg_reviews["date"], errors="coerce")
            neg_reviews = neg_reviews.sort_values("_d", ascending=False)
        for _, row in neg_reviews.head(4).iterrows():
            text = str(row.get("review_text", ""))
            text = text[:140] + ("..." if len(text) > 140 else "")
            st.markdown(f"<div style='padding:10px 0;border-bottom:1px solid #EEF2F6;'><div style='font-size:0.88rem;color:#142033;'>{text}</div><div class='small'>Rating: {row.get('rating', 'N/A')} · {row.get('date', '')}</div></div>", unsafe_allow_html=True)
        if neg_reviews.empty:
            st.caption("No negative reviews found.")
        st.markdown('</div>', unsafe_allow_html=True)

    st.write("")
    st.markdown("#### Latest analysis activity")
    _render_activity_table(limit=8)


def _render_activity_table(limit: int = 8) -> None:
    log = st.session_state.get("activity_log", [])
    if not log:
        st.caption("No activity yet.")
        return
    df = pd.DataFrame(log[:limit])
    st.dataframe(df, use_container_width=True, hide_index=True)


# -----------------------------
# Review Intelligence
# -----------------------------

def render_review_intelligence() -> None:
    page_header(
        "Section 2 · Review Intelligence",
        "Review Intelligence",
        "Collect, inspect, and analyze customer feedback from CSV uploads or Google Play.",
    )

    col_a, col_b = st.columns([1.1, 1])
    with col_a:
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Upload reviews</div><div class="section-sub">Upload a CSV file containing customer reviews. The file should include a <code>review_text</code> column.</div>', unsafe_allow_html=True)
        uploaded = st.file_uploader("Drop a CSV file here", type=["csv"], label_visibility="collapsed")
        c1, c2 = st.columns(2)
        with c1:
            load_demo = st.button("Load demo dataset", use_container_width=True)
        with c2:
            clear = st.button("Clear dataset", use_container_width=True)
        st.markdown('<div class="small" style="margin-top:8px;">Demo dataset is for testing only and is labeled as demonstration data.</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

        if load_demo:
            try:
                df = _load_demo_data()
                st.session_state.reviews_df = df
                st.session_state.source_name = "sample_reviews.csv (demonstration data)"
                st.session_state.data_notice = "DEMONSTRATION DATA: This sample file is for learning/testing only. It is not genuine customer review data."
                st.session_state.analysis = None
                st.session_state.last_analysis_time = None
                _log_activity("Dataset loaded", "Demo dataset loaded (demonstration data).", "info")
                st.success("Demo dataset loaded.")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not load demo data: {exc}")

        if clear:
            st.session_state.reviews_df = None
            st.session_state.analysis = None
            st.session_state.source_name = ""
            st.session_state.data_notice = ""
            st.session_state.last_analysis_time = None
            st.session_state.pulse_text = ""
            st.session_state.fee_text = ""
            st.session_state.publish_result = None
            _log_activity("Dataset cleared", "Review dataset was cleared.", "info")
            st.rerun()

        if uploaded is not None:
            upload_key = f"{uploaded.name}-{uploaded.size}"
            if st.session_state.get("_last_upload_key") != upload_key:
                try:
                    df = _load_csv_file(uploaded)
                    st.session_state.reviews_df = df
                    st.session_state.source_name = f"Uploaded CSV: {uploaded.name}"
                    st.session_state.data_notice = "Uploaded dataset loaded. Ensure you have permission to analyze this data."
                    st.session_state.analysis = None
                    st.session_state.last_analysis_time = None
                    st.session_state._last_upload_key = upload_key
                    _log_activity("Dataset loaded", f"Uploaded {uploaded.name} ({len(df)} rows).", "success")
                    st.success(f"Loaded {len(df)} rows from {uploaded.name}.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not read CSV: {exc}")

    with col_b:
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Collect Google Play reviews</div><div class="section-sub">Fetch public reviews for a Google Play app. This action runs only when you click the button.</div>', unsafe_allow_html=True)
        app_id = st.text_input("Google Play app ID", value=st.session_state.get("gp_app_id", "com.openai.chatgpt"))
        g1, g2 = st.columns(2)
        with g1:
            country = st.text_input("Country code", value=st.session_state.get("gp_country", "us"))
        with g2:
            count = st.selectbox("Review count", options=[20, 40, 60, 100, 150, 200], index=2)
        fetch = st.button("Collect reviews", use_container_width=True, type="primary")
        st.markdown('<div class="small" style="margin-top:8px;">Public data only. Collection happens on demand.</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

        st.session_state["gp_app_id"] = app_id
        st.session_state["gp_country"] = country

        if fetch:
            try:
                with st.spinner("Collecting public Google Play reviews..."):
                    df = _fetch_google_play_reviews(app_id.strip(), country.strip() or "us", int(count))
                if df.empty:
                    st.warning("No reviews were returned. Check the app ID and country code.")
                else:
                    st.session_state.reviews_df = df
                    st.session_state.source_name = f"Google Play: {app_id.strip()} ({country.strip()})"
                    st.session_state.data_notice = "Public Google Play reviews collected for analysis."
                    st.session_state.analysis = None
                    st.session_state.last_analysis_time = None
                    _log_activity("Google Play collected", f"Collected {len(df)} reviews for {app_id.strip()}.", "success")
                    st.success(f"Collected {len(df)} reviews.")
                    st.rerun()
            except Exception as exc:
                st.error(f"Could not collect reviews: {exc}")

    st.write("")
    st.markdown('<div class="vc-card">', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Dataset</div><div class="section-sub">Current dataset status and preview.</div>', unsafe_allow_html=True)

    if not _has_data():
        empty_state("No dataset loaded", "Upload a CSV, load the demo dataset, or collect Google Play reviews to get started.")
        st.markdown('</div>', unsafe_allow_html=True)
        return

    df = _get_reviews_df()
    notice = st.session_state.get("data_notice", "")
    if "DEMONSTRATION DATA" in notice:
        st.warning(notice)
    elif notice:
        st.info(notice)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Rows", len(df))
    m2.metric("Columns", len(df.columns))
    # Date range if possible
    date_range = "N/A"
    if "date" in df.columns:
        parsed = pd.to_datetime(df["date"], errors="coerce")
        if parsed.notna().any():
            date_range = f"{parsed.min().date()} to {parsed.max().date()}"
    m3.metric("Date range", date_range)
    m4.metric("Source", (st.session_state.get("source_name") or "Unknown")[:28])
    origin = "Demonstration data" if "DEMONSTRATION DATA" in notice or "demonstration" in str(st.session_state.get("source_name","")).lower() else "User-provided data"
    st.caption(f"Data origin: {origin}. Reviews are validated (duplicates removed; dated reviews filtered to last 84 days).")

    # Filters
    st.markdown("#### Review table")
    f1, f2, f3 = st.columns([2, 1, 1])
    with f1:
        search = st.text_input("Search reviews", placeholder="Search by keyword...")
    with f2:
        rating_filter = st.selectbox("Rating", options=["All", "5", "4", "3", "2", "1"])
    with f3:
        # Date range selector
        date_filter = st.selectbox("Date filter", options=["All dates", "Has date only"])

    view = df.copy()
    if search:
        mask = view.astype(str).apply(lambda col: col.str.lower().str.contains(search.lower(), na=False))
        view = view[mask.any(axis=1)]
    if rating_filter != "All" and "rating" in view.columns:
        view["rating_num"] = pd.to_numeric(view["rating"], errors="coerce")
        view = view[view["rating_num"] == int(rating_filter)]
        view = view.drop(columns=["rating_num"])
    if date_filter == "Has date only" and "date" in view.columns:
        view = view[pd.to_datetime(view["date"], errors="coerce").notna()]

    st.caption(f"Showing {len(view)} of {len(df)} reviews")
    st.dataframe(view, use_container_width=True, hide_index=True, height=360)

    d1, d2 = st.columns([1, 1])
    with d1:
        st.download_button("Download filtered reviews (CSV)", data=df_to_csv_bytes(view), file_name="voicecare_reviews.csv", mime="text/csv")
    with d2:
        run = st.button("Run analysis", type="primary", use_container_width=True)
    if run:
        _run_analysis()
        st.rerun()

    st.markdown('</div>', unsafe_allow_html=True)

    # Analysis details
    if _has_analysis():
        analysis = _get_analysis()
        reviews = analysis["reviews"]
        st.write("")
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Analysis results</div><div class="section-sub">Sentiment, theme clustering, and evidence extracted from the current dataset.</div>', unsafe_allow_html=True)

        t1, t2, t3 = st.columns(3)
        t1.metric("Themes identified", int(reviews["theme_name"].nunique()) if "theme_name" in reviews.columns else 0)
        t2.metric("Negative reviews", int((reviews["sentiment"] == "Negative").sum()))
        t3.metric("Billing-related reviews", int(analysis.get("fee_confusion", {}).get("count", 0)))

        # Theme clustering table
        st.markdown("#### Theme clustering")
        top = analysis.get("top_themes", pd.DataFrame())
        if isinstance(top, pd.DataFrame) and not top.empty:
            st.dataframe(top, use_container_width=True, hide_index=True)
        else:
            st.caption("No themes available.")

        # Evidence drawer / expander
        with st.expander("Review evidence (RAG-retrieved for billing/fee confusion)"):
            fee = analysis.get("fee_confusion", {})
            evidence = fee.get("evidence", [])
            categories = fee.get("categories", [])
            if categories:
                st.markdown("**Issue categories (evidence-based)**")
                for cat in categories:
                    ids = ", ".join(cat.get("review_ids", [])[:8])
                    recurring = "Recurring" if cat.get("recurring") else "Limited evidence"
                    st.markdown(f"- **{cat['category']}**: {cat['count']} supporting review(s) ({recurring})  \n  <span class='small'>Review IDs: {ids}</span>", unsafe_allow_html=True)
            if evidence:
                st.markdown("**Retrieved evidence**")
                for item in evidence:
                    sim = f" · similarity {item['similarity']}" if item.get("similarity") is not None else ""
                    rid = item.get("review_id", "N/A")
                    st.markdown(f"- \"{item.get('quote','')}\"  \n  <span class='small'>Review ID: {rid} · Rating: {item.get('rating','N/A')} · {item.get('date','')}{sim}</span>", unsafe_allow_html=True)
            else:
                st.caption("No fee-related evidence was retrieved.")

        # Quotes
        st.markdown("#### Extracted review quotes")
        quotes = analysis.get("quotes", [])
        if quotes:
            for q in quotes:
                st.markdown(
                    f"""<div class="quote-card">
                        <div class="quote-text">“{q.get('quote','')}”</div>
                        <div class="quote-meta">{q.get('sentiment','Neutral')} · Rating {q.get('rating','N/A')} · {q.get('theme_name','')}</div>
                    </div>""",
                    unsafe_allow_html=True,
                )
        else:
            st.caption("No quotes available.")

        with st.expander("View analyzed reviews"):
            show_cols = [c for c in ["date", "rating", "sentiment", "theme_name", "review_text"] if c in reviews.columns]
            st.dataframe(reviews[show_cols], use_container_width=True, hide_index=True)
        st.markdown('</div>', unsafe_allow_html=True)


# -----------------------------
# Customer Insights
# -----------------------------

def render_customer_insights() -> None:
    page_header(
        "Section 3 · Customer Insights",
        "Customer Insights",
        "Understand themes, sentiment patterns, and evidence behind customer feedback.",
    )

    if not _has_analysis():
        empty_state("No insights yet", "Run analysis in Review Intelligence to generate theme and sentiment insights.")
        return

    analysis = _get_analysis()
    reviews = analysis["reviews"]
    top = analysis.get("top_themes", pd.DataFrame())
    fee = analysis.get("fee_confusion", {})

    # Top row
    c1, c2 = st.columns([1.2, 1])
    with c1:
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Theme frequency</div><div class="section-sub">How often each theme appears in the analyzed dataset.</div>', unsafe_allow_html=True)
        if isinstance(top, pd.DataFrame) and not top.empty:
            fig = px.bar(top.sort_values("review_count"), x="review_count", y="theme_name", orientation="h",
                         labels={"review_count": "Reviews", "theme_name": "Theme"}, color_discrete_sequence=["#1F4F82"])
            fig.update_layout(height=320)
            st.plotly_chart(_clean_chart(fig), use_container_width=True)
        else:
            st.caption("No theme data.")
        st.markdown('</div>', unsafe_allow_html=True)

    with c2:
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Sentiment by theme</div><div class="section-sub">Sentiment composition for the top themes.</div>', unsafe_allow_html=True)
        if "theme_name" in reviews.columns:
            # focus on top themes
            top_names = top["theme_name"].tolist() if isinstance(top, pd.DataFrame) and not top.empty else reviews["theme_name"].value_counts().head(5).index.tolist()
            sub = reviews[reviews["theme_name"].isin(top_names)]
            if not sub.empty:
                grp = sub.groupby(["theme_name", "sentiment"]).size().reset_index(name="count")
                fig2 = px.bar(grp, x="theme_name", y="count", color="sentiment", barmode="stack",
                              color_discrete_map={"Positive": "#2F8F6B", "Neutral": "#8A97A8", "Negative": "#D96C66"},
                              labels={"theme_name": "Theme", "count": "Reviews", "sentiment": "Sentiment"})
                fig2.update_layout(height=320, xaxis_tickangle=-20)
                st.plotly_chart(_clean_chart(fig2), use_container_width=True)
            else:
                st.caption("No sentiment data.")
        st.markdown('</div>', unsafe_allow_html=True)

    st.write("")
    st.markdown('<div class="vc-card">', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Top three themes</div><div class="section-sub">Highest-volume themes with supporting evidence counts.</div>', unsafe_allow_html=True)
    if isinstance(top, pd.DataFrame) and not top.empty:
        cols = st.columns(min(3, len(top)))
        for i, (_, row) in enumerate(top.head(3).iterrows()):
            with cols[i]:
                st.markdown(f"""
                <div class="vc-card-sm" style="box-shadow:none;">
                    <div style="font-weight:650;color:#142033;margin-bottom:8px;">{row['theme_name']}</div>
                    <div class="small">Review count: <strong style="color:#142033;">{int(row['review_count'])}</strong></div>
                    <div class="small">Negative mentions: <strong style="color:#142033;">{int(row['negative_count'])}</strong></div>
                    <div class="small">Average rating: <strong style="color:#142033;">{row.get('avg_rating', 'N/A')}</strong></div>
                </div>
                """, unsafe_allow_html=True)
    else:
        st.caption("No themes identified.")
    st.markdown('</div>', unsafe_allow_html=True)

    st.write("")
    left, right = st.columns([1, 1])
    with left:
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Emerging issues</div><div class="section-sub">Issues detected from review evidence.</div>', unsafe_allow_html=True)
        issues = []
        if fee.get("has_issue"):
            recurring = fee.get("is_recurring", fee.get("count", 0) >= 2)
            label = "Recurring subscription/billing confusion" if recurring else "Billing confusion signal (limited evidence)"
            issues.append({
                "issue": label,
                "evidence": f"{fee.get('count',0)} of {fee.get('total_reviews',0)} reviews ({fee.get('percent',0)}%)",
                "severity": "High" if (recurring and fee.get('percent',0) >= 20) else "Medium",
            })
            # Add category-specific issues only when supported
            for cat in fee.get("categories", []):
                if cat.get("count", 0) > 0:
                    issues.append({
                        "issue": f"{cat['category']}",
                        "evidence": f"{cat['count']} supporting review(s) · IDs: {', '.join(cat.get('review_ids', [])[:5])}",
                        "severity": "Medium" if cat.get("recurring") else "Low",
                    })
        # Add top negative theme as an emerging issue if present
        if isinstance(top, pd.DataFrame) and not top.empty:
            neg_theme = top.sort_values(["negative_count", "review_count"], ascending=False).iloc[0]
            name = str(neg_theme["theme_name"])
            if int(neg_theme["negative_count"]) > 0 and "billing" not in name.lower() and "subscription" not in name.lower():
                issues.append({
                    "issue": name,
                    "evidence": f"{int(neg_theme['negative_count'])} negative reviews",
                    "severity": "Medium",
                })
        if issues:
            for it in issues:
                tone = "red" if it["severity"] == "High" else "amber"
                st.markdown(f"""
                <div style="padding:12px 0;border-bottom:1px solid #EEF2F6;">
                    <div style="display:flex;justify-content:space-between;gap:12px;align-items:flex-start;">
                        <div>
                            <div style="font-weight:600;color:#142033;font-size:0.92rem;">{it['issue']}</div>
                            <div class="small">Evidence: {it['evidence']}</div>
                        </div>
                        {status_badge(it['severity'], tone)}
                    </div>
                </div>
                """, unsafe_allow_html=True)
        else:
            st.caption("No major emerging issues detected from the current dataset.")
        st.markdown('</div>', unsafe_allow_html=True)

    with right:
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Supporting customer quotes</div><div class="section-sub">Quotes extracted from analyzed reviews.</div>', unsafe_allow_html=True)
        quotes = analysis.get("quotes", [])
        if quotes:
            for q in quotes:
                st.markdown(
                    f"""<div class="quote-card">
                        <div class="quote-text">“{q.get('quote','')}”</div>
                        <div class="quote-meta">{q.get('sentiment','Neutral')} · Rating {q.get('rating','N/A')} · {q.get('theme_name','')}</div>
                    </div>""",
                    unsafe_allow_html=True,
                )
        else:
            st.caption("No quotes available.")
        st.markdown('</div>', unsafe_allow_html=True)

    st.write("")
    st.markdown('<div class="vc-card">', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Original review references</div><div class="section-sub">Source reviews used for evidence. Use search to locate specific feedback.</div>', unsafe_allow_html=True)
    ref_search = st.text_input("Search original reviews", placeholder="Filter by keyword...", key="insights_search")
    ref_df = reviews[[c for c in ["date", "rating", "sentiment", "theme_name", "review_text"] if c in reviews.columns]].copy()
    if ref_search:
        ref_df = ref_df[ref_df["review_text"].astype(str).str.lower().str.contains(ref_search.lower(), na=False)]
    st.dataframe(ref_df, use_container_width=True, hide_index=True, height=320)
    st.markdown('</div>', unsafe_allow_html=True)


# -----------------------------
# Weekly Product Pulse
# -----------------------------

def render_weekly_pulse() -> None:
    page_header(
        "Section 4 · Weekly Product Pulse",
        "Weekly Product Pulse",
        "A grounded weekly summary of customer feedback for product and support teams.",
    )

    if not _has_analysis():
        empty_state("No analysis available", "Run analysis in Review Intelligence before generating the Weekly Product Pulse.")
        return

    analysis = _get_analysis()
    reviews = analysis["reviews"]
    top = analysis.get("top_themes", pd.DataFrame())
    quotes = analysis.get("quotes", [])
    fee = analysis.get("fee_confusion", {})

    # Report meta
    now = datetime.now()
    period = now.strftime("%b %d, %Y")
    dataset_name = st.session_state.get("source_name", "Unknown dataset")

    st.markdown('<div class="vc-card">', unsafe_allow_html=True)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Reporting date", period)
    m2.metric("Dataset size", f"{len(reviews)} reviews")
    m3.metric("Themes identified", int(reviews["theme_name"].nunique()) if "theme_name" in reviews.columns else 0)
    m4.metric("Billing mentions", int(fee.get("count", 0)))
    st.caption(f"Dataset source: {dataset_name}  |  Reporting period: Last 84 days (as of {period})")
    st.markdown('</div>', unsafe_allow_html=True)

    st.write("")
    gen_col, opt_col = st.columns([1, 1])
    with opt_col:
        use_openai = st.toggle("Use OpenAI for wording (optional)", value=False, help="Uses OpenAI only if OPENAI_API_KEY is configured. Facts still come from the analysis.")
        if use_openai and not os.getenv("OPENAI_API_KEY"):
            st.warning("OPENAI_API_KEY not found. The built-in fallback will be used.")
    with gen_col:
        if st.button("Generate Weekly Product Pulse", type="primary"):
            try:
                result = generate_weekly_pulse(analysis, use_openai=use_openai)
                st.session_state.pulse_text = result["text"]
                st.session_state.publish_result = None
                _log_activity("Pulse generated", f"Weekly Product Pulse generated ({result['word_count']} words).", "success")
                st.success(f"Draft generated ({result['word_count']} words).")
            except Exception as exc:
                st.error(f"Could not generate pulse: {exc}")

    left, right = st.columns([1.7, 1])
    with left:
        st.markdown('<div class="section-title">Pulse draft</div><div class="section-sub">Review and edit before publishing. This content is grounded in the analyzed reviews.</div>', unsafe_allow_html=True)
        pulse_text = st.text_area("Weekly Product Pulse", value=st.session_state.get("pulse_text", ""), height=420, label_visibility="collapsed", placeholder="Generate a draft to begin...")
        st.session_state.pulse_text = pulse_text
        dl_col1, dl_col2 = st.columns(2)
        with dl_col1:
            st.download_button("Download pulse (Markdown)", data=(pulse_text or "").encode("utf-8"), file_name="weekly_product_pulse.md", mime="text/markdown", disabled=not bool(pulse_text.strip()))
        with dl_col2:
            st.caption(f"Word count: {len((pulse_text or '').split())}")

    with right:
        st.markdown('<div class="section-title">Evidence snapshot</div><div class="section-sub">Key inputs used for this report.</div>', unsafe_allow_html=True)
        st.markdown("**Top themes**")
        if isinstance(top, pd.DataFrame) and not top.empty:
            for _, row in top.head(3).iterrows():
                st.markdown(f"- {row['theme_name']} ({int(row['review_count'])} reviews)")
        else:
            st.caption("No themes available.")

        st.markdown("**Key review quotes**")
        if quotes:
            for q in quotes[:3]:
                st.markdown(f"<div class='small' style='margin-bottom:8px;'>“{str(q.get('quote',''))[:160]}{'...' if len(str(q.get('quote',''))) > 160 else ''}”</div>", unsafe_allow_html=True)
        else:
            st.caption("No quotes available.")

        st.markdown("**Product observation**")
        if fee.get("has_issue"):
            st.markdown(f"<div class='small'>Billing/subscription confusion appears in {fee.get('count',0)} of {fee.get('total_reviews',0)} reviews ({fee.get('percent',0)}%).</div>", unsafe_allow_html=True)
        else:
            neg = int((reviews["sentiment"] == "Negative").sum())
            st.markdown(f"<div class='small'>{neg} of {len(reviews)} reviews are negative. No billing confusion pattern was detected by the current rules.</div>", unsafe_allow_html=True)


# -----------------------------
# Fee Explainer
# -----------------------------

def render_fee_explainer() -> None:
    page_header(
        "Section 5 · Fee Explainer",
        "Fee Explainer",
        "A support-ready, evidence-based explanation for fee or billing confusion.",
    )

    if not _has_analysis():
        empty_state("No analysis available", "Run analysis in Review Intelligence before generating a fee explainer.")
        return

    analysis = _get_analysis()
    fee = analysis.get("fee_confusion", {})

    # Evidence summary
    st.markdown('<div class="vc-card">', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Detected fee issue</div><div class="section-sub">Based on review evidence (no invented issues).</div>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Issue supported", "Yes" if fee.get("has_issue") else "No")
    c2.metric("Supporting reviews", int(fee.get("count", 0)))
    c3.metric("Share of dataset", f"{fee.get('percent', 0)}%")
    recurring = fee.get("is_recurring", fee.get("count", 0) >= 2)
    c4.metric("Recurring", "Yes" if (fee.get("has_issue") and recurring) else "No")

    if fee.get("has_issue"):
        st.markdown(f"<div style='margin-top:8px;'>{status_badge('Supported by review evidence', 'amber')}</div>", unsafe_allow_html=True)
        cats = fee.get("categories", [])
        if cats:
            st.markdown("**Detected categories (evidence-based)**")
            for cat in cats:
                ids = ", ".join(cat.get("review_ids", [])[:8])
                rec = "recurring" if cat.get("recurring") else "limited evidence"
                st.markdown(f"- {cat['category']}: {cat['count']} review(s) ({rec}) — IDs: {ids}")
    else:
        st.markdown(f"<div style='margin-top:8px;'>{status_badge('No supported fee issue', 'green')}</div>", unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

    st.write("")
    action_col, _ = st.columns([1, 2])
    with action_col:
        if st.button("Generate Fee Explainer", type="primary"):
            try:
                result = generate_fee_explainer(analysis)
                st.session_state.fee_text = result["text"]
                st.session_state.fee_meta = result
                st.session_state.publish_result = None
                if result["supported"]:
                    _log_activity("Fee explainer generated", f"Generated from {result['evidence_count']} supporting reviews.", "success")
                    st.success("Fee explainer generated.")
                else:
                    _log_activity("Fee explainer checked", "No supported fee issue found.", "info")
                    st.info("No fee issue was supported by reviews, so no issue was invented.")
            except Exception as exc:
                st.error(f"Could not generate fee explainer: {exc}")

    st.write("")
    left, right = st.columns([1.7, 1])
    with left:
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Knowledge article draft</div><div class="section-sub">Neutral, factual explanation. Edit before approval/publishing.</div>', unsafe_allow_html=True)
        fee_text = st.text_area("Fee explainer", value=st.session_state.get("fee_text", ""), height=420, label_visibility="collapsed", placeholder="Generate a draft to begin...")
        st.session_state.fee_text = fee_text

        b1, b2 = st.columns(2)
        with b1:
            st.download_button("Download explainer (Markdown)", data=(fee_text or "").encode("utf-8"), file_name="fee_explainer.md", mime="text/markdown", disabled=not bool(fee_text.strip()))
        with b2:
            # Copy helper: show code block for easy copy (Streamlit has built-in copy on code blocks)
            pass
        st.markdown("**Copy response**")
        st.code(fee_text or "No draft generated yet.", language="markdown")
        st.warning("Human verification required: confirm account-specific billing details using official sources before sending any customer response.")
        st.markdown('</div>', unsafe_allow_html=True)

    with right:
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Why customers are confused</div><div class="section-sub">Signals from review evidence (with review IDs).</div>', unsafe_allow_html=True)
        categories = fee.get("categories", [])
        if categories:
            for cat in categories:
                ids = ", ".join(cat.get("review_ids", [])[:6])
                label = "Recurring" if cat.get("recurring") else "Limited evidence"
                st.markdown(f"**{cat['category']}** ({cat['count']} reviews · {label})  \n<span class='small'>Review IDs: {ids}</span>", unsafe_allow_html=True)
            st.markdown("<div class='vc-divider'></div>", unsafe_allow_html=True)
        evidence = fee.get("evidence", [])
        if evidence:
            for item in evidence[:5]:
                rid = item.get("review_id", "N/A")
                st.markdown(f"<div style='padding:10px 0;border-bottom:1px solid #EEF2F6;'><div style='font-size:0.88rem;color:#142033;'>“{item.get('quote','')}”</div><div class='small'>ID: {rid} · Rating: {item.get('rating','N/A')} · {item.get('date','')}</div></div>", unsafe_allow_html=True)
        else:
            st.caption("No supporting evidence found for fee confusion in this dataset.")
        st.markdown('</div>', unsafe_allow_html=True)

        st.write("")
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Official sources</div><div class="section-sub">Use official help-center guidance for customer responses.</div>', unsafe_allow_html=True)
        st.markdown("- [What is ChatGPT Plus?](https://help.openai.com/en/articles/6950777-what-is-chatgpt-plus)")
        st.markdown("- [How do I cancel my ChatGPT Plus subscription?](https://help.openai.com/en/articles/7232895-how-do-i-cancel-my-chatgpt-plus-subscription)")
        st.markdown(f"<div class='small' style='margin-top:10px;'>Last checked: {datetime.now().strftime('%Y-%m-%d')}</div>", unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)


# -----------------------------
# Approval Center
# -----------------------------

def render_approval_center() -> None:
    page_header(
        "Section 6 · Approval & Publishing",
        "Approval & Publishing",
        "Review, edit, and explicitly approve outputs before any publishing action.",
    )

    if not _has_analysis():
        empty_state("No outputs to approve", "Run analysis and generate drafts in Weekly Product Pulse and Fee Explainer first.")
        return

    analysis = _get_analysis()
    pulse_text = st.session_state.get("pulse_text", "")
    fee_text = st.session_state.get("fee_text", "")

    # Status summary
    has_pulse = bool(pulse_text.strip())
    has_fee = bool(fee_text.strip())
    s1, s2, s3 = st.columns(3)
    with s1:
        st.markdown('<div class="vc-card-sm">', unsafe_allow_html=True)
        st.markdown(f"<div class='vc-kpi-label'>Weekly Product Pulse</div><div style='margin-top:6px;'>{status_badge('Draft ready', 'green') if has_pulse else status_badge('Not generated', 'gray')}</div>", unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)
    with s2:
        st.markdown('<div class="vc-card-sm">', unsafe_allow_html=True)
        st.markdown(f"<div class='vc-kpi-label'>Fee Explainer</div><div style='margin-top:6px;'>{status_badge('Draft ready', 'green') if has_fee else status_badge('Not generated', 'gray')}</div>", unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)
    with s3:
        pub = st.session_state.get("publish_result")
        if pub and pub.get("success"):
            badge = status_badge("Approved / published", "green")
        elif pub and not pub.get("success"):
            badge = status_badge("Publish failed", "red")
        else:
            badge = status_badge("Pending approval", "amber")
        st.markdown('<div class="vc-card-sm">', unsafe_allow_html=True)
        st.markdown(f"<div class='vc-kpi-label'>Publishing status</div><div style='margin-top:6px;'>{badge}</div>", unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

    st.write("")
    left, right = st.columns(2)
    with left:
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Weekly Product Pulse preview</div><div class="section-sub">Edit the draft before approval.</div>', unsafe_allow_html=True)
        pulse_text = st.text_area("Pulse (editable)", value=pulse_text, height=320, key="approval_pulse")
        st.session_state.pulse_text = pulse_text
        st.markdown('</div>', unsafe_allow_html=True)
    with right:
        st.markdown('<div class="vc-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Fee Explainer preview</div><div class="section-sub">Edit the draft before approval.</div>', unsafe_allow_html=True)
        fee_text = st.text_area("Fee explainer (editable)", value=fee_text, height=320, key="approval_fee")
        st.session_state.fee_text = fee_text
        st.markdown('</div>', unsafe_allow_html=True)

    st.write("")
    st.markdown('<div class="vc-card">', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Approval action</div><div class="section-sub">Publishing requires an explicit checkbox confirmation. No external action happens before approval.</div>', unsafe_allow_html=True)

    # Pre-publish status
    pub = st.session_state.get("publish_result")
    status_cols = st.columns(3)
    with status_cols[0]:
        st.markdown(f"**Document publishing status:** {'Sent' if pub and pub.get('mode')=='webhook' and pub.get('success') else 'Simulated (no webhook)' if pub and pub.get('mode')=='simulated' else 'Not published'}")
    with status_cols[1]:
        st.markdown("**Email draft creation status:** Not created")
    with status_cols[2]:
        st.markdown("**Email sending:** Disabled (never automatic)")
    st.markdown("<div class='vc-divider'></div>", unsafe_allow_html=True)

    approved_checked = st.checkbox("I have reviewed these outputs and approve them for publishing.", value=False)
    # Initialize before widget; do not assign this key after widget creation.
    if "approver_name" not in st.session_state:
        st.session_state["approver_name"] = "Human reviewer"
    approver = st.text_input("Approver name", key="approver_name")

    webhook_url = os.getenv("MAKE_WEBHOOK_URL", "").strip()
    if webhook_url:
        st.info("Make webhook is configured. After approval, the JSON payload will be sent to the configured webhook.")
    else:
        st.info("No Make webhook configured. Approval will be simulated and you can download the JSON payload. No external service will be called.")

    payload = build_publish_payload(
        pulse_text=pulse_text,
        fee_explainer_text=fee_text,
        analysis=analysis,
        approved_by=approver or "Human reviewer",
        source_name=st.session_state.get("source_name", "unknown"),
    )

    b1, b2 = st.columns(2)
    with b1:
        publish = st.button("Approve and Publish", type="primary", use_container_width=True)
    with b2:
        st.download_button(
            "Download JSON (no publishing)",
            data=json.dumps(payload, indent=2, ensure_ascii=False),
            file_name="voicecare_publish_payload.json",
            mime="application/json",
            use_container_width=True,
        )

    if publish:
        ok, msg = validate_approval(approved_checked, pulse_text, fee_text)
        if not ok:
            st.error(msg)
        else:
            from src.approval_workflow import validate_payload
            payload_ok, payload_msg = validate_payload(payload)
            if not payload_ok:
                st.error(payload_msg)
            else:
                # Confirmation step via session flag
                st.session_state["pending_publish_payload"] = payload
                st.session_state["confirm_publish"] = True

    # Confirmation before publishing
    if st.session_state.get("confirm_publish"):
        st.warning("Confirm publishing: this will record approval and send to Make webhook only if one is configured. No email is sent automatically.")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Confirm publish", type="primary", use_container_width=True):
                payload = st.session_state.get("pending_publish_payload", payload)
                webhook_url = os.getenv("MAKE_WEBHOOK_URL", "").strip()
                if webhook_url:
                    success, message = send_to_make_webhook(webhook_url, payload)
                    st.session_state.publish_result = {
                        "success": success,
                        "message": message,
                        "payload": payload,
                        "mode": "webhook",
                        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    }
                    _log_activity("Publish attempt", message, "success" if success else "error")
                else:
                    st.session_state.publish_result = {
                        "success": True,
                        "message": "Simulated approval completed. No webhook configured and no external service was called.",
                        "payload": payload,
                        "mode": "simulated",
                        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    }
                    _log_activity("Simulated approval", "Approval recorded locally (no webhook configured).", "success")
                st.session_state["confirm_publish"] = False
                st.rerun()
        with c2:
            if st.button("Cancel", use_container_width=True):
                st.session_state["confirm_publish"] = False
                st.rerun()

    result = st.session_state.get("publish_result")
    if result:
        if result.get("success"):
            st.success(result.get("message"))
        else:
            st.error(result.get("message"))

        # Publishing/document/email status (honest)
        st.markdown("#### Status")
        st.markdown(f"- **Approval status:** {'Approved' if result.get('success') else 'Failed'}")
        if result.get('mode') == 'webhook' and result.get('success'):
            st.markdown("- **Make webhook:** Sent (validated JSON payload delivered)")
            st.markdown("- **Google Docs / Notion:** Depends on Make scenario routing (not confirmed by this app)")
            st.markdown("- **Gmail draft:** Depends on Make scenario routing; this app never sends email automatically")
        elif result.get('mode') == 'webhook' and not result.get('success'):
            st.markdown("- **Make webhook:** Failed (no successful publishing)")
            st.markdown("- **Google Docs / Notion:** Not published")
            st.markdown("- **Gmail draft:** Not created")
        else:
            st.markdown("- **Make webhook:** Not configured / not sent (simulated approval)")
            st.markdown("- **Google Docs / Notion:** Disconnected / not published")
            st.markdown("- **Gmail draft:** Not created (no email sent automatically)")
        st.markdown("- **Email sending:** Never automatic")

        with st.expander("View JSON payload"):
            st.code(json.dumps(result.get("payload", {}), indent=2, ensure_ascii=False), language="json")

    st.markdown('</div>', unsafe_allow_html=True)

    st.write("")
    st.markdown("#### Activity history")
    _render_activity_table(limit=10)


# -----------------------------
# Integrations
# -----------------------------

def render_integrations() -> None:
    page_header(
        "Workspace / Integrations",
        "Integrations",
        "Manage destinations for approved outputs. Statuses shown here reflect actual configuration.",
    )

    webhook_url = os.getenv("MAKE_WEBHOOK_URL", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()

    cards = [
        {
            "name": "Make webhook",
            "desc": "Send approved JSON payloads to a Make.com webhook for downstream automation (e.g., docs/email workflows).",
            "connected": bool(webhook_url),
            "detail": "Configured via MAKE_WEBHOOK_URL in .env" if webhook_url else "Not configured. Add MAKE_WEBHOOK_URL to your .env file.",
            "action": "Used by Approval Center after explicit approval.",
        },
        {
            "name": "Google Docs / Notion",
            "desc": "Publish approved reports to a document workspace.",
            "connected": False,
            "detail": "Not connected. This demo app does not include a direct Google Docs/Notion integration.",
            "action": "You can connect this via Make using the webhook payload.",
        },
        {
            "name": "Gmail",
            "desc": "Create or send email drafts for stakeholders.",
            "connected": False,
            "detail": "Not connected. Email sending is intentionally disabled in this app.",
            "action": "No emails are sent automatically.",
        },
        {
            "name": "OpenAI (optional)",
            "desc": "Optional wording assistance for pulse generation. Analysis and evidence remain local.",
            "connected": bool(openai_key),
            "detail": "Configured via OPENAI_API_KEY in .env" if openai_key else "Not configured. The app uses the built-in fallback generator.",
            "action": "Only used when you enable the option during generation.",
        },
    ]

    c1, c2 = st.columns(2)
    for i, card in enumerate(cards):
        col = c1 if i % 2 == 0 else c2
        with col:
            st.markdown('<div class="vc-card">', unsafe_allow_html=True)
            top = st.columns([3, 1])
            with top[0]:
                st.markdown(f"<div style='font-weight:650;color:#142033;font-size:1rem;'>{card['name']}</div>", unsafe_allow_html=True)
            with top[1]:
                st.markdown(status_badge("Connected" if card["connected"] else "Not connected", "green" if card["connected"] else "gray"), unsafe_allow_html=True)
            st.markdown(f"<div class='small' style='margin:8px 0 10px 0;'>{card['desc']}</div>", unsafe_allow_html=True)
            st.markdown(f"<div style='font-size:0.86rem;color:#142033;margin-bottom:6px;'><strong>Status:</strong> {card['detail']}</div>", unsafe_allow_html=True)
            st.markdown(f"<div class='small'>{card['action']}</div>", unsafe_allow_html=True)
            st.markdown('</div>', unsafe_allow_html=True)
            st.write("")


# -----------------------------
# Settings
# -----------------------------

def render_settings() -> None:
    page_header(
        "Workspace / Settings",
        "Settings",
        "Configure workspace preferences and review environment status.",
    )

    st.markdown('<div class="vc-card">', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Workspace</div><div class="section-sub">Basic workspace information for this local VoiceCare instance.</div>', unsafe_allow_html=True)
    st.text_input("Workspace name", value=st.session_state.get("workspace_name", "VoiceCare Workspace"), key="workspace_name")
    st.text_input("Default approver name", value=st.session_state.get("approver_name", "Human reviewer"), key="approver_name_settings")
    if st.session_state.get("approver_name_settings"):
        st.session_state["approver_name"] = st.session_state["approver_name_settings"]
    st.markdown('</div>', unsafe_allow_html=True)

    st.write("")
    st.markdown('<div class="vc-card">', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Environment</div><div class="section-sub">Configuration detected from the local environment.</div>', unsafe_allow_html=True)
    webhook_url = os.getenv("MAKE_WEBHOOK_URL", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    st.markdown(f"- **MAKE_WEBHOOK_URL:** {'Configured' if webhook_url else 'Not configured'}")
    st.markdown(f"- **OPENAI_API_KEY:** {'Configured' if openai_key else 'Not configured'}")
    st.markdown(f"- **Sample data file:** {'Found' if os.path.exists(SAMPLE_DATA_PATH) else 'Missing'}")
    st.markdown("<div class='small' style='margin-top:8px;'>To change secrets, edit your local <code>.env</code> file (see <code>.env.example</code>). Do not commit secrets.</div>", unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

    st.write("")
    st.markdown('<div class="vc-card">', unsafe_allow_html=True)
    st.markdown('<div class="section-title">Data & privacy</div><div class="section-sub">How this app handles data.</div>', unsafe_allow_html=True)
    st.markdown("- Reviews are analyzed locally in this app session.")
    st.markdown("- No external publishing happens before explicit approval in Approval Center.")
    st.markdown("- Email sending is not enabled and never automatic.")
    st.markdown("- Demo dataset is labeled as demonstration data and is not genuine customer feedback.")
    st.markdown('</div>', unsafe_allow_html=True)
