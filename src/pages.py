"""
pages.py

Simplified 3-section UI for VoiceCare (Dashboard, Reviews, Reports & Approval).
Preserves existing backend analysis/RAG/pulse/fee/approval logic.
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
from src.approval_workflow import build_publish_payload, validate_approval, validate_payload
from src.fee_explainer import generate_fee_explainer
from src.pulse_generator import generate_weekly_pulse
from src.review_analyzer import build_analysis
from src.ui import badge, df_to_csv_bytes, empty_state, format_time, kpi_card, page_header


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
    log.insert(0, {"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "action": action, "detail": detail, "status": status})
    st.session_state["activity_log"] = log[:30]


def _clean_chart(fig):
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=10, t=10, b=10),
        font=dict(color="#0F172A", family="Inter, sans-serif", size=13),
        legend=dict(font=dict(color="#0F172A", size=12), orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    fig.update_xaxes(showgrid=False, linecolor="#D7DEE8", tickfont=dict(color="#334155", size=12), title_font=dict(color="#0F172A", size=13))
    fig.update_yaxes(gridcolor="#E6EAF0", linecolor="#D7DEE8", tickfont=dict(color="#334155", size=12), title_font=dict(color="#0F172A", size=13))
    return fig


def _load_csv_file(uploaded_file) -> pd.DataFrame:
    return pd.read_csv(uploaded_file)


def _load_demo_data() -> pd.DataFrame:
    return pd.read_csv(SAMPLE_DATA_PATH)


def _fetch_google_play_reviews(app_id: str, country: str, count: int) -> pd.DataFrame:
    from google_play_scraper import Sort, reviews

    result, _ = reviews(app_id, lang="en", country=country, sort=Sort.NEWEST, count=count)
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
        st.session_state["analysis_flash"] = ("error", "No review data is loaded. Add a dataset first.")
        return
    try:
        with st.spinner("Analyzing reviews (cleaning, sentiment, themes, billing signals)..."):
            source_name = st.session_state.get("source_name", "")
            result = build_analysis(df, source_name=source_name)
        analyzed = result.get("reviews", pd.DataFrame())
        if analyzed is None or analyzed.empty:
            st.session_state.analysis = None
            st.session_state["analysis_flash"] = ("error", "Analysis completed but no valid reviews remained after validation (check dates/empty text/duplicates).")
            return
        st.session_state.analysis = result
        st.session_state.last_analysis_time = datetime.now()
        st.session_state.pulse_text = ""
        st.session_state.fee_text = ""
        st.session_state.publish_result = None
        removed = len(df) - len(analyzed)
        msg = f"Analyzed {len(analyzed)} reviews."
        if removed > 0:
            msg += f" {removed} row(s) excluded (duplicates, invalid/old dates outside last 84 days, or empty text)."
        _log_activity("Analysis completed", msg, "success")
        st.session_state["analysis_flash"] = ("success", msg)
    except Exception as exc:
        st.session_state.analysis = None
        _log_activity("Analysis failed", str(exc), "error")
        st.session_state["analysis_flash"] = ("error", f"Could not analyze reviews: {exc}")


def _is_demo_data() -> bool:
    notice = str(st.session_state.get("data_notice", ""))
    src = str(st.session_state.get("source_name", ""))
    return ("DEMONSTRATION DATA" in notice) or ("demonstration" in src.lower())


def _build_recommendations(analysis: dict) -> list[dict]:
    """Build evidence-based recommendations from actual analysis results."""
    reviews = analysis.get("reviews", pd.DataFrame())
    top = analysis.get("top_themes", pd.DataFrame())
    fee = analysis.get("fee_confusion", {})
    recs = []
    if isinstance(top, pd.DataFrame) and not top.empty:
        # Prioritize by negative count then review count
        ranked = top.sort_values(["negative_count", "review_count"], ascending=False)
        for _, row in ranked.head(3).iterrows():
            theme = str(row["theme_name"])
            neg = int(row.get("negative_count", 0))
            total = int(row.get("review_count", 0))
            if "billing" in theme.lower() or "subscription" in theme.lower() or "payment" in theme.lower():
                action = "Clarify billing/subscription flows and add proactive charge/renewal communication."
            elif neg > 0:
                action = f"Investigate and reduce friction in '{theme}' (highest negative impact in this theme)."
            else:
                action = f"Protect and improve the experience for '{theme}' (high volume theme)."
            recs.append({"priority": "High" if neg >= max(2, total // 3) else "Medium", "recommendation": action, "evidence": f"{theme}: {total} reviews, {neg} negative"})
    # Fee-specific recommendation from actual evidence
    if fee.get("has_issue"):
        cats = fee.get("categories", [])
        if cats:
            top_cat = cats[0]
            recs.append({
                "priority": "High" if top_cat.get("recurring") else "Medium",
                "recommendation": f"Address '{top_cat['category']}' with clearer in-product messaging/support article (evidence-backed).",
                "evidence": f"{top_cat['count']} supporting reviews (IDs: {', '.join(top_cat.get('review_ids', [])[:5])})",
            })
        else:
            recs.append({
                "priority": "Medium",
                "recommendation": "Review billing-related feedback and create a support clarification for the detected confusion pattern.",
                "evidence": f"{fee.get('count',0)} billing-related reviews detected",
            })
    # If no themes/recs, provide a safe data-driven fallback
    if not recs and isinstance(reviews, pd.DataFrame) and not reviews.empty:
        neg = int((reviews["sentiment"] == "Negative").sum())
        recs.append({"priority": "Medium" if neg else "Low", "recommendation": "Monitor negative feedback and collect more targeted reviews for clearer theme signals.", "evidence": f"{neg} negative reviews out of {len(reviews)} total"})
    return recs[:5]


def _render_analysis_results(compact: bool = False) -> None:
    """Render real analysis results from session state."""
    if not _has_analysis():
        return
    analysis = _get_analysis()
    reviews = analysis.get("reviews", pd.DataFrame())
    top = analysis.get("top_themes", pd.DataFrame())
    fee = analysis.get("fee_confusion", {})
    if not isinstance(reviews, pd.DataFrame) or reviews.empty:
        st.warning("Analysis exists but contains no review rows.")
        return

    total = len(reviews)
    pos = int((reviews["sentiment"] == "Positive").sum())
    neu = int((reviews["sentiment"] == "Neutral").sum())
    neg = int((reviews["sentiment"] == "Negative").sum())
    pos_pct = (pos / total * 100) if total else 0
    neu_pct = (neu / total * 100) if total else 0
    neg_pct = (neg / total * 100) if total else 0

    st.markdown("### AI Analysis Results")
    src = st.session_state.get("source_name", "Unknown dataset")
    badge_txt = "Demo data" if _is_demo_data() else "Real/user-provided data"
    st.caption(f"Source: {src} · {badge_txt} · Last analyzed: {format_time(st.session_state.get('last_analysis_time'))}")

    # A. Sentiment overview
    st.markdown("#### A. Sentiment Overview")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total reviews analysed", f"{total}")
    m2.metric("Positive", f"{pos}", f"{pos_pct:.1f}%")
    m3.metric("Negative", f"{neg}", f"{neg_pct:.1f}%")
    m4.metric("Neutral", f"{neu}", f"{neu_pct:.1f}%")

    chart_df = pd.DataFrame({"Sentiment": ["Positive", "Neutral", "Negative"], "Reviews": [pos, neu, neg]})
    fig = px.bar(chart_df, x="Sentiment", y="Reviews", color="Sentiment",
                 color_discrete_map={"Positive": "#059669", "Neutral": "#7C3AED", "Negative": "#E11D48"},
                 text="Reviews")
    fig.update_layout(height=280, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(color="#0F172A"), margin=dict(l=10,r=10,t=10,b=10), showlegend=False)
    fig.update_traces(textposition="outside")
    fig.update_yaxes(gridcolor="#E6EAF0", tickfont=dict(color="#334155"))
    fig.update_xaxes(tickfont=dict(color="#334155"))
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False}, key=f"analysis_sentiment_bar_{'compact' if compact else 'full'}")

    # B. Feedback themes
    st.markdown("#### B. Feedback Themes")
    if "theme_name" in reviews.columns and not reviews.empty:
        theme_df = (
            reviews.groupby("theme_name")
            .agg(Reviews=("review_text", "count"),
                 Negative=("sentiment", lambda s: (s == "Negative").sum()),
                 Positive=("sentiment", lambda s: (s == "Positive").sum()),
                 Avg_rating=("rating", "mean"))
            .reset_index()
            .sort_values(["Reviews", "Negative"], ascending=False)
            .head(5)
            .rename(columns={"theme_name": "Theme"})
        )
        theme_df["Avg_rating"] = pd.to_numeric(theme_df["Avg_rating"], errors="coerce").round(2)
        st.dataframe(theme_df[["Theme", "Reviews", "Positive", "Negative", "Avg_rating"]], use_container_width=True, hide_index=True)
    elif isinstance(top, pd.DataFrame) and not top.empty:
        st.dataframe(top.head(5), use_container_width=True, hide_index=True)
    else:
        st.caption("No themes extracted.")

    # C. AI-generated insights (derived from real data)
    st.markdown("#### C. AI-Generated Insights")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Main customer complaints / pain points**")
        complaints = reviews[reviews["sentiment"] == "Negative"].copy()
        if not complaints.empty:
            for _, row in complaints.head(3).iterrows():
                txt = str(row.get("review_text","")).strip()
                st.markdown(f"- {txt[:180]}{'...' if len(txt) > 180 else ''}")
        else:
            st.markdown("- No negative complaints detected in the analyzed dataset.")
        st.markdown("**Recurring pain points (evidence-based)**")
        if fee.get("has_issue"):
            for cat in fee.get("categories", [])[:3]:
                st.markdown(f"- {cat['category']}: {cat['count']} supporting review(s)")
        elif isinstance(top, pd.DataFrame) and not top.empty:
            neg_theme = top.sort_values(["negative_count","review_count"], ascending=False).iloc[0]
            st.markdown(f"- {neg_theme['theme_name']}: {int(neg_theme['negative_count'])} negative review(s)")
        else:
            st.markdown("- No recurring pain-point pattern detected.")
    with c2:
        st.markdown("**Most appreciated features / positives**")
        positives = reviews[reviews["sentiment"] == "Positive"].copy()
        if not positives.empty:
            for _, row in positives.head(3).iterrows():
                txt = str(row.get("review_text","")).strip()
                st.markdown(f"- {txt[:180]}{'...' if len(txt) > 180 else ''}")
        else:
            st.markdown("- No positive highlights detected in the analyzed dataset.")
        st.markdown("**Emerging feedback patterns**")
        if isinstance(top, pd.DataFrame) and not top.empty:
            for _, row in top.head(3).iterrows():
                st.markdown(f"- {row['theme_name']} ({int(row['review_count'])} reviews, {int(row['negative_count'])} negative)")
        else:
            st.markdown("- Not enough data for theme patterns.")

    # D. Recommendations
    st.markdown("#### D. Recommendations")
    recs = _build_recommendations(analysis)
    if recs:
        rec_df = pd.DataFrame(recs)
        rec_df.index = range(1, len(rec_df) + 1)
        st.dataframe(rec_df, use_container_width=True)
    else:
        st.caption("No recommendations generated.")

    # E. Review classification
    st.markdown("#### E. Review Classification")
    show_cols = [c for c in ["date", "rating", "sentiment", "theme_name", "review_text"] if c in reviews.columns]
    class_df = reviews[show_cols].copy().rename(columns={"review_text":"Review","rating":"Rating","date":"Date","sentiment":"Sentiment","theme_name":"Theme"})
    if "Rating" in class_df.columns:
        class_df["Rating"] = pd.to_numeric(class_df["Rating"], errors="coerce")
    max_rows = 10 if compact else len(class_df)
    st.caption(f"Showing {min(max_rows, len(class_df))} of {len(class_df)} classified reviews")
    st.dataframe(
        class_df.head(max_rows),
        use_container_width=True,
        hide_index=True,
        height=320 if compact else 420,
        column_config={
            "Date": st.column_config.TextColumn("Date", width="small"),
            "Rating": st.column_config.NumberColumn("Rating", width="small", format="%d ⭐"),
            "Sentiment": st.column_config.TextColumn("Sentiment", width="small"),
            "Theme": st.column_config.TextColumn("Theme", width="medium"),
            "Review": st.column_config.TextColumn("Review", width="large"),
        },
    )


# -----------------------------
# Dashboard (Section 1)
# -----------------------------

def render_dashboard() -> None:
    hour = datetime.now().hour
    greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
    page_header("Overview", "VoiceCare Dashboard", "Customer feedback insights at a glance")

    if not _has_analysis():
        c1, c2, c3, c4 = st.columns(4)
        with c1: st.markdown(kpi_card("Total Reviews", "—", "Load data to begin", "#2563EB", "#DBEAFE"), unsafe_allow_html=True)
        with c2: st.markdown(kpi_card("Positive", "—", "No analysis yet", "#059669", "#D1FAE5"), unsafe_allow_html=True)
        with c3: st.markdown(kpi_card("Negative", "—", "No analysis yet", "#E11D48", "#FFE4E6"), unsafe_allow_html=True)
        with c4: st.markdown(kpi_card("Billing Issues", "—", "No analysis yet", "#D97706", "#FEF3C7"), unsafe_allow_html=True)
        st.write("")
        empty_state("No analysis yet", "Go to Reviews, load a dataset (or demo), then click Run Analysis to see real insights.")
        return

    analysis = _get_analysis()
    reviews = analysis["reviews"]
    fee = analysis.get("fee_confusion", {})
    total = len(reviews)
    pos = int((reviews["sentiment"] == "Positive").sum())
    neu = int((reviews["sentiment"] == "Neutral").sum())
    neg = int((reviews["sentiment"] == "Negative").sum())
    billing = int(fee.get("count", 0))
    pos_pct = (pos / total * 100) if total else 0
    neu_pct = (neu / total * 100) if total else 0
    neg_pct = (neg / total * 100) if total else 0
    bill_pct = (billing / total * 100) if total else 0

    c1, c2, c3, c4 = st.columns(4)
    with c1: st.markdown(kpi_card("Total Reviews", f"{total:,}", "Analyzed dataset", "#2563EB", "#DBEAFE"), unsafe_allow_html=True)
    with c2: st.markdown(kpi_card("Positive", f"{pos_pct:.1f}%", f"{pos:,} reviews", "#059669", "#D1FAE5"), unsafe_allow_html=True)
    with c3: st.markdown(kpi_card("Negative", f"{neg_pct:.1f}%", f"{neg:,} reviews", "#E11D48", "#FFE4E6"), unsafe_allow_html=True)
    with c4: st.markdown(kpi_card("Billing Issues", f"{bill_pct:.1f}%", f"{billing:,} mentions", "#D97706", "#FEF3C7"), unsafe_allow_html=True)

    st.write("")
    left, right = st.columns([5, 7], gap="large")

    with left:
        st.markdown('<div class="card-title">Sentiment Breakdown</div><div class="card-sub">Overall distribution of review sentiment</div>', unsafe_allow_html=True)
        sent_df = pd.DataFrame({
            "Sentiment": ["Positive", "Neutral", "Negative"],
            "Count": [pos, neu, neg],
        })
        fig = go.Figure(data=[go.Pie(
            labels=sent_df["Sentiment"],
            values=sent_df["Count"],
            hole=0.72,
            marker=dict(colors=["#059669", "#7C3AED", "#E11D48"]),
            textinfo="none",
            hovertemplate="%{label}: %{value} (%{percent})<extra></extra>",
        )])
        fig.update_layout(
            height=280, showlegend=False, margin=dict(l=10, r=10, t=10, b=10),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#0F172A", family="Inter, sans-serif"),
            annotations=[dict(text=f"<b>{pos_pct:.1f}%</b><br><span style='color:#065F46;font-size:12px'>Positive</span>", x=0.5, y=0.5, font_size=20, showarrow=False, font=dict(color="#0F172A"))],
        )
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False}, key="dashboard_sentiment_donut")
        l1, l2, l3 = st.columns(3)
        l1.markdown(f"<div style='text-align:center;font-size:0.78rem;color:#334155;'><span style='color:#059669;font-weight:700;'>●</span> Positive<br><b style='color:#0F172A;'>{pos_pct:.1f}%</b></div>", unsafe_allow_html=True)
        l2.markdown(f"<div style='text-align:center;font-size:0.78rem;color:#334155;'><span style='color:#7C3AED;font-weight:700;'>●</span> Neutral<br><b style='color:#0F172A;'>{neu_pct:.1f}%</b></div>", unsafe_allow_html=True)
        l3.markdown(f"<div style='text-align:center;font-size:0.78rem;color:#334155;'><span style='color:#E11D48;font-weight:700;'>●</span> Negative<br><b style='color:#0F172A;'>{neg_pct:.1f}%</b></div>", unsafe_allow_html=True)

    with right:
        top = analysis.get("top_themes", pd.DataFrame())
        st.markdown('<div class="glass" style="margin-bottom:16px;">', unsafe_allow_html=True)
        st.markdown('<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;"><div class="card-title" style="margin:0;">Top 3 Themes</div><div style="font-size:0.75rem;color:#64748B;font-weight:600;">Review count</div></div>', unsafe_allow_html=True)
        if isinstance(top, pd.DataFrame) and not top.empty:
            colors = [("#FFE4E6", "#9F1239", "#E11D48"), ("#EDE9FE", "#6D28D9", "#7C3AED"), ("#DBEAFE", "#1D4ED8", "#2563EB")]
            for i, (_, row) in enumerate(top.head(3).iterrows()):
                bg, textc, dot = colors[i % len(colors)]
                name = str(row["theme_name"])
                cnt = int(row["review_count"])
                st.markdown(
                    f"""<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 14px;border-radius:12px;background:rgba(255,255,255,0.56);border:1px solid rgba(255,255,255,0.75);margin-bottom:8px;">
                        <div style="display:flex;align-items:center;gap:10px;">
                            <span style="width:10px;height:10px;border-radius:999px;background:{dot};display:inline-block;"></span>
                            <div style="font-size:0.9rem;font-weight:700;color:#0F172A;">{name}</div>
                        </div>
                        <span style="background:{bg};color:{textc};padding:4px 10px;border-radius:999px;font-size:0.75rem;font-weight:700;">{cnt}</span>
                    </div>""",
                    unsafe_allow_html=True,
                )
        else:
            st.caption("No themes available.")
        st.markdown('</div>', unsafe_allow_html=True)

        # Billing Issue Summary (one card only)
        st.markdown('<div class="glass">', unsafe_allow_html=True)
        supported = bool(fee.get("has_issue"))
        badge_html = badge("Supported", "green") if supported else badge("Not Supported", "gray")
        st.markdown(
            f"""<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;margin-bottom:8px;">
                <div>
                    <div class="card-title" style="margin-bottom:2px;">Billing Issue Summary</div>
                    <div style="font-size:0.75rem;color:#64748B;">Detected only when supported by review evidence</div>
                </div>
                {badge_html}
            </div>""",
            unsafe_allow_html=True,
        )
        if supported:
            top_cat = fee.get("categories", [{}])[0] if fee.get("categories") else {}
            cat_name = top_cat.get("category", "Billing/subscription confusion")
            count = int(fee.get("count", 0))
            st.markdown(f"<div style='font-size:0.9rem;color:#0F172A;margin:8px 0 12px 0;'><strong>{cat_name}</strong> detected in customer reviews (evidence-based).</div>", unsafe_allow_html=True)
            st.markdown(
                f"""<div style="display:flex;justify-content:space-between;align-items:center;padding-top:10px;border-top:1px solid rgba(255,255,255,0.75);">
                    <span style="font-size:0.78rem;color:#475569;">Supporting review count</span>
                    <span style="font-size:0.9rem;font-weight:700;color:#9F1239;">{count} reviews</span>
                </div>""",
                unsafe_allow_html=True,
            )
        else:
            st.markdown("<div style='font-size:0.9rem;color:#475569;margin:8px 0 12px 0;'>No supported billing/subscription issue detected in the current dataset.</div>", unsafe_allow_html=True)
            st.markdown(
                """<div style="display:flex;justify-content:space-between;align-items:center;padding-top:10px;border-top:1px solid rgba(255,255,255,0.75);">
                    <span style="font-size:0.78rem;color:#475569;">Supporting review count</span>
                    <span style="font-size:0.9rem;font-weight:700;color:#64748B;">0 reviews</span>
                </div>""",
                unsafe_allow_html=True,
            )
        st.markdown('</div>', unsafe_allow_html=True)

    # Small trust note
    note = "Demo dataset (sample data, not genuine customer reviews)." if _is_demo_data() else "Analysis based on loaded dataset."
    st.caption(f"{note} Evidence-based insights only. Last analysis: {format_time(st.session_state.get('last_analysis_time'))}.")

    st.write("")
    _render_analysis_results(compact=False)# -----------------------------
# Reviews (Section 2)
# -----------------------------

def render_reviews() -> None:
    page_header("Collect & Analyze", "Reviews", "Upload CSV feedback or collect Google Play reviews, then run analysis.")

    a, b = st.columns(2, gap="large")
    with a:
        st.markdown('<div class="card-title">Upload CSV</div><div class="card-sub">Import a CSV file containing reviews (must include a review_text column)</div>', unsafe_allow_html=True)
        uploaded = st.file_uploader("Drop CSV file here or click to browse", type=["csv"], label_visibility="collapsed")
        b1, b2 = st.columns(2)
        with b1:
            load_demo = st.button("Load demo dataset", use_container_width=True)
        with b2:
            clear = st.button("Clear dataset", use_container_width=True)
        st.caption("Demo dataset is for testing only and is labeled as demonstration data.")

        if load_demo:
            try:
                df = _load_demo_data()
                st.session_state.reviews_df = df
                st.session_state.source_name = "sample_reviews.csv (demonstration data)"
                st.session_state.data_notice = "DEMONSTRATION DATA: This sample file is for learning/testing only. It is not genuine customer review data."
                st.session_state.analysis = None
                st.session_state.last_analysis_time = None
                st.session_state.pulse_text = ""
                st.session_state.fee_text = ""
                st.session_state.publish_result = None
                _log_activity("Dataset loaded", "Demo dataset loaded (demonstration data).", "info")
                st.success("Demo dataset loaded.")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not load demo data: {exc}")

        if clear:
            for k in ["reviews_df", "analysis", "source_name", "data_notice", "last_analysis_time", "pulse_text", "fee_text", "publish_result"]:
                st.session_state[k] = "" if k in ("source_name","data_notice","pulse_text","fee_text") else None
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
                    st.session_state.pulse_text = ""
                    st.session_state.fee_text = ""
                    st.session_state.publish_result = None
                    st.session_state._last_upload_key = upload_key
                    _log_activity("Dataset loaded", f"Uploaded {uploaded.name} ({len(df)} rows).", "success")
                    st.success(f"Loaded {len(df)} rows from {uploaded.name}.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not read CSV: {exc}")

    with b:
        st.markdown('<div class="card-title">Collect Google Play Reviews</div><div class="card-sub">Fetch recent public store reviews by package ID (runs only when clicked)</div>', unsafe_allow_html=True)
        app_id = st.text_input("App ID", value=st.session_state.get("gp_app_id", "com.openai.chatgpt"))
        g1, g2 = st.columns(2)
        with g1:
            country = st.text_input("Country", value=st.session_state.get("gp_country", "us"))
        with g2:
            count = st.selectbox("Count", options=[20, 40, 60, 100, 150, 200], index=2)
        fetch = st.button("Collect Reviews", use_container_width=True)
        st.caption("Public data only. Collection happens on demand.")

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
                    st.session_state.pulse_text = ""
                    st.session_state.fee_text = ""
                    st.session_state.publish_result = None
                    _log_activity("Google Play collected", f"Collected {len(df)} reviews for {app_id.strip()}.", "success")
                    st.success(f"Collected {len(df)} reviews.")
                    st.rerun()
            except Exception as exc:
                st.error(f"Could not collect reviews: {exc}")

    st.write("")
    # Status + Run analysis bar
    bar1, bar2 = st.columns([3, 1])
    with bar1:
        if _has_analysis():
            msg = f"Analysis complete. Dashboard and Reports updated. ({st.session_state.get('source_name','')})"
        elif _has_data():
            msg = f"Dataset ready ({len(_get_reviews_df())} rows). Run analysis to update Dashboard and Reports."
        else:
            msg = "No dataset loaded yet. Upload a CSV, load demo data, or collect Google Play reviews."
        st.markdown(f"<div style='font-size:0.9rem;color:#475569;padding-top:8px;'>{msg}</div>", unsafe_allow_html=True)
    with bar2:
        run = st.button("▶ Run Analysis", type="primary", use_container_width=True, disabled=not _has_data())
    if run:
        _run_analysis()
        st.rerun()

    # Show analysis result message after rerun
    flash = st.session_state.pop("analysis_flash", None)
    if flash:
        kind, msg = flash
        if kind == "success":
            st.success(msg)
        elif kind == "error":
            st.error(msg)
            st.info("Check that your dataset includes a 'review_text' column and valid review rows.")

    # Reviews table
    st.write("")
    st.markdown('<div class="card-title">Review Table</div><div class="card-sub">Preview loaded reviews (search and filter)</div>', unsafe_allow_html=True)
    if not _has_data():
        empty_state("No reviews loaded", "Load demo data, upload a CSV, or collect Google Play reviews.")
        return

    df = _get_reviews_df().copy()
    if _is_demo_data():
        st.warning("DEMONSTRATION DATA: This sample data is for testing only and is not genuine customer review data.")

    f1, f2, f3 = st.columns([3, 1, 1])
    with f1:
        q = st.text_input("Search reviews", placeholder="Search reviews...", label_visibility="collapsed")
    with f2:
        rating_filter = st.selectbox("Rating", options=["All ratings", "5", "4", "3", "2", "1"], label_visibility="collapsed")
    with f3:
        show_all = st.toggle("View all", value=False)

    view = df.copy()
    # Remove empty rows
    if "review_text" in view.columns:
        view = view[view["review_text"].astype(str).str.strip() != ""].copy()
    if q:
        mask = view.astype(str).apply(lambda col: col.str.lower().str.contains(q.lower(), na=False))
        view = view[mask.any(axis=1)]
    if rating_filter != "All ratings" and "rating" in view.columns:
        rnum = pd.to_numeric(view["rating"], errors="coerce")
        view = view[rnum == int(rating_filter)]

    # Add analysis columns if available
    if _has_analysis():
        arev = _get_analysis().get("reviews", pd.DataFrame())
        if isinstance(arev, pd.DataFrame) and not arev.empty and "review_text" in arev.columns and "review_text" in view.columns:
            lookup = arev.drop_duplicates(subset=["review_text"])[["review_text", "sentiment", "theme_name"]].copy()
            lookup = lookup.rename(columns={"sentiment": "Sentiment", "theme_name": "Theme"})
            view = view.merge(lookup, on="review_text", how="left")

    # Select display columns
    display_cols = []
    for c in ["date", "rating", "Sentiment", "sentiment", "Theme", "theme_name", "review_text"]:
        if c in view.columns and c not in display_cols:
            if c == "sentiment" and "Sentiment" in view.columns:
                continue
            if c == "theme_name" and "Theme" in view.columns:
                continue
            display_cols.append(c)
    if not display_cols:
        display_cols = list(view.columns)[:6]
    show_df = view[display_cols].copy()
    rename = {"review_text": "Review", "rating": "Rating", "date": "Date", "sentiment": "Sentiment", "theme_name": "Theme"}
    show_df = show_df.rename(columns=rename)

    # Clean display types
    if "Rating" in show_df.columns:
        show_df["Rating"] = pd.to_numeric(show_df["Rating"], errors="coerce")
    if "Date" in show_df.columns:
        show_df["Date"] = show_df["Date"].astype(str).replace({"nan": "", "NaT": ""})

    limit = len(show_df) if show_all else min(10, len(show_df))
    st.caption(f"Showing {min(limit, len(show_df))} of {len(show_df)} reviews")
    st.dataframe(
        show_df.head(limit),
        use_container_width=True,
        hide_index=True,
        height=380,
        column_config={
            "Date": st.column_config.TextColumn("Date", width="small"),
            "Rating": st.column_config.NumberColumn("Rating", width="small", format="%d ⭐"),
            "Sentiment": st.column_config.TextColumn("Sentiment", width="small"),
            "Theme": st.column_config.TextColumn("Theme", width="medium"),
            "Review": st.column_config.TextColumn("Review", width="large"),
        },
    )

    # Compact analysis summary on Reviews page
    if _has_analysis():
        st.write("")
        _render_analysis_results(compact=True)
# -----------------------------
# Reports & Approval (Section 3)
# -----------------------------

def render_reports_approval() -> None:
    page_header("Generate & Review", "Reports & Approval", "Review generated summaries and approve before publishing.")

    if not _has_analysis():
        empty_state("No analysis available", "Run analysis in Reviews first. Then you can generate the Weekly Product Pulse and Fee Explainer here.")
        return

    analysis = _get_analysis()
    reviews = analysis["reviews"]
    fee = analysis.get("fee_confusion", {})

    # Two editor panels
    left, right = st.columns(2, gap="large")
    with left:
        h1, h2, h3 = st.columns([2, 1, 1])
        with h1:
            st.markdown('<div class="card-title">Weekly Product Pulse</div>', unsafe_allow_html=True)
        with h2:
            gen_pulse = st.button("Generate Pulse", use_container_width=True)
        with h3:
            st.download_button("Download", data=(st.session_state.get("pulse_text","") or "").encode("utf-8"), file_name="weekly_product_pulse.md", mime="text/markdown", use_container_width=True, disabled=not bool(st.session_state.get("pulse_text","").strip()))
        if gen_pulse:
            try:
                result = generate_weekly_pulse(analysis, use_openai=False)
                st.session_state.pulse_text = result["text"]
                st.session_state.publish_result = None
                _log_activity("Pulse generated", f"Weekly Product Pulse generated ({result['word_count']} words).", "success")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not generate pulse: {exc}")
        pulse_text = st.text_area("Weekly Product Pulse editor", value=st.session_state.get("pulse_text", ""), height=280, label_visibility="collapsed", placeholder="Click Generate Pulse to create a draft...")
        st.session_state.pulse_text = pulse_text
        st.caption(f"Word count: {len((pulse_text or '').split())} / 250 max")

    with right:
        h1, h2, h3 = st.columns([2, 1, 1])
        with h1:
            st.markdown('<div class="card-title">Fee Explainer</div>', unsafe_allow_html=True)
        with h2:
            gen_fee = st.button("Generate Fee Explainer", use_container_width=True)
        with h3:
            st.download_button("Download", data=(st.session_state.get("fee_text","") or "").encode("utf-8"), file_name="fee_explainer.md", mime="text/markdown", use_container_width=True, disabled=not bool(st.session_state.get("fee_text","").strip()))
        if gen_fee:
            try:
                result = generate_fee_explainer(analysis)
                st.session_state.fee_text = result["text"]
                st.session_state.publish_result = None
                if result.get("supported"):
                    _log_activity("Fee explainer generated", f"Generated from {result.get('evidence_count',0)} supporting review(s).", "success")
                else:
                    _log_activity("Fee explainer checked", "No supported fee issue found.", "info")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not generate fee explainer: {exc}")
        fee_text = st.text_area("Fee Explainer editor", value=st.session_state.get("fee_text", ""), height=280, label_visibility="collapsed", placeholder="Click Generate Fee Explainer to create a draft...")
        st.session_state.fee_text = fee_text
        st.caption("Evidence-based only. If no fee issue is supported, no issue is invented.")

    # Copy helper (simple)
    with st.expander("Copy Fee Explainer text"):
        st.code(st.session_state.get("fee_text", "") or "No draft generated yet.", language="markdown")

    st.write("")
    st.markdown('<div class="card-title">Approval</div>', unsafe_allow_html=True)
    top1, top2 = st.columns([3, 1])
    with top1:
        st.markdown(
            """<div style="display:flex;align-items:center;gap:8px;font-size:0.82rem;color:#475569;margin-bottom:6px;">
                <span style="color:#7C3AED;font-weight:700;">●</span>
                <span>Human approval required before publishing · No automatic email sending</span>
            </div>""",
            unsafe_allow_html=True,
        )
    with top2:
        pub = st.session_state.get("publish_result")
        if pub and pub.get("success") and pub.get("mode") == "webhook":
            status_txt = "Published to webhook"
            status_color = "#059669"
        elif pub and pub.get("success") and pub.get("mode") == "simulated":
            status_txt = "Simulated (no webhook)"
            status_color = "#7C3AED"
        elif pub and not pub.get("success"):
            status_txt = "Publish failed"
            status_color = "#E11D48"
        else:
            status_txt = "Not published"
            status_color = "#64748B"
        st.markdown(f"<div style='text-align:right;font-size:0.8rem;font-weight:700;color:{status_color};'>{status_txt}</div>", unsafe_allow_html=True)

    st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
    c1, c2, c3 = st.columns([2, 2, 1.2])
    with c1:
        # Initialize before widget
        if "approver_name" not in st.session_state:
            st.session_state["approver_name"] = ""
        st.text_input("Approver name", key="approver_name", placeholder="Enter your name")
    with c2:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        approved_checked = st.checkbox("I have reviewed and approve this content", value=False)
    with c3:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        publish_clicked = st.button("Approve & Publish", key="approve_publish", type="primary", use_container_width=True, disabled=not approved_checked)

    webhook_url = os.getenv("MAKE_WEBHOOK_URL", "").strip()
    if webhook_url:
        st.caption("Make webhook is configured. Approved payload will be sent after confirmation.")
    else:
        st.caption("No Make webhook configured. Approval will be simulated (no external call). You can download JSON.")

    # Build payload (for download/preview)
    payload = build_publish_payload(
        pulse_text=st.session_state.get("pulse_text", ""),
        fee_explainer_text=st.session_state.get("fee_text", ""),
        analysis=analysis,
        approved_by=st.session_state.get("approver_name", "") or "Human reviewer",
        source_name=st.session_state.get("source_name", "unknown"),
    )

    d1, d2 = st.columns([1, 1])
    with d1:
        st.download_button("Download JSON (no publishing)", data=json.dumps(payload, indent=2, ensure_ascii=False), file_name="voicecare_publish_payload.json", mime="application/json", use_container_width=True)
    with d2:
        pass

    if publish_clicked:
        ok, msg = validate_approval(approved_checked, st.session_state.get("pulse_text", ""), st.session_state.get("fee_text", ""))
        if not ok:
            st.error(msg)
        else:
            payload_ok, payload_msg = validate_payload(payload)
            if not payload_ok:
                st.error(payload_msg)
            else:
                st.session_state["pending_publish_payload"] = payload
                st.session_state["confirm_publish"] = True

    if st.session_state.get("confirm_publish"):
        st.warning("Confirm publishing: this records approval and sends JSON to Make webhook only if configured. No email is sent automatically.")
        cc1, cc2 = st.columns(2)
        with cc1:
            if st.button("Confirm publish", key="confirm_publish_button", type="primary", use_container_width=True):
                p = st.session_state.get("pending_publish_payload", payload)
                webhook_url = os.getenv("MAKE_WEBHOOK_URL", "").strip()
                if webhook_url:
                    success, message = send_to_make_webhook(webhook_url, p)
                    st.session_state.publish_result = {"success": success, "message": message, "payload": p, "mode": "webhook", "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
                    _log_activity("Publish attempt", message, "success" if success else "error")
                else:
                    st.session_state.publish_result = {"success": True, "message": "Simulated approval completed. No webhook configured and no external service was called.", "payload": p, "mode": "simulated", "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
                    _log_activity("Simulated approval", "Approval recorded locally (no webhook configured).", "success")
                st.session_state["confirm_publish"] = False
                st.rerun()
        with cc2:
            if st.button("Cancel", use_container_width=True):
                st.session_state["confirm_publish"] = False
                st.rerun()

    result = st.session_state.get("publish_result")
    if result:
        if result.get("success"):
            st.success(result.get("message"))
        else:
            st.error(result.get("message"))
        st.markdown(
            f"""<div class="note" style="margin-top:8px;">
            <strong>Approval status:</strong> {"Approved" if result.get("success") else "Failed"} ·
            <strong>Webhook:</strong> {"Sent" if result.get("mode")=="webhook" and result.get("success") else "Not sent / simulated" if result.get("mode")=="simulated" else "Failed"} ·
            <strong>Email sending:</strong> Never automatic
            </div>""",
            unsafe_allow_html=True,
        )

    # end approval section
