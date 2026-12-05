"""
pulse_generator.py

Creates the "Weekly Product Pulse" for VoiceCare.

The pulse is grounded in actual reviews from the analysis.
It can optionally use OpenAI for nicer wording, but it also works
without any API key (fallback mode).
"""

from __future__ import annotations

import os
from datetime import datetime
from typing import Dict, List

import pandas as pd


def generate_weekly_pulse(analysis: Dict, use_openai: bool = False) -> Dict:
    """
    Generate a Weekly Product Pulse.

    Returns a dict with:
        text: the pulse as markdown/text
        word_count: number of words
        grounded_quotes: the real quotes used
        used_openai: whether OpenAI was used
    """
    top_themes = analysis.get("top_themes", pd.DataFrame())
    quotes = analysis.get("quotes", [])
    fee_confusion = analysis.get("fee_confusion", {})
    reviews_df = analysis.get("reviews", pd.DataFrame())

    # Try OpenAI first only when requested and configured.
    if use_openai and os.getenv("OPENAI_API_KEY"):
        try:
            text = _generate_with_openai(top_themes, quotes, fee_confusion, reviews_df)
            text = _enforce_word_limit(text, 250)
            return {
                "text": text,
                "word_count": _word_count(text),
                "grounded_quotes": quotes[:3],
                "used_openai": True,
            }
        except Exception:
            # If OpenAI fails, we safely fall back to the built-in generator.
            pass

    text = _generate_fallback(top_themes, quotes, fee_confusion, reviews_df)
    text = _enforce_word_limit(text, 250)
    return {
        "text": text,
        "word_count": _word_count(text),
        "grounded_quotes": quotes[:3],
        "used_openai": False,
    }


def _generate_fallback(
    top_themes: pd.DataFrame,
    quotes: List[Dict],
    fee_confusion: Dict,
    reviews_df: pd.DataFrame,
) -> str:
    """Build a clear pulse without any external AI service."""
    total = len(reviews_df) if reviews_df is not None else 0
    negative = int((reviews_df["sentiment"] == "Negative").sum()) if total and "sentiment" in reviews_df.columns else 0
    week_label = datetime.now().strftime("%B %d, %Y")
    is_demo = False
    if isinstance(reviews_df, pd.DataFrame) and "data_origin" in reviews_df.columns:
        is_demo = reviews_df["data_origin"].astype(str).str.lower().str.contains("demonstration").any()

    # Theme lines (top 3).
    theme_lines = []
    if isinstance(top_themes, pd.DataFrame) and not top_themes.empty:
        for _, row in top_themes.head(3).iterrows():
            theme_lines.append(
                f"- {row['theme_name']} ({int(row['review_count'])} reviews)"
            )
    else:
        theme_lines.append("- Not enough review data to identify themes yet.")

    # Quotes (3) - label carefully for demo data.
    quote_label = "Demonstration sample quotes" if is_demo else "Real customer quotes"
    quote_lines = []
    for q in quotes[:3]:
        quote_lines.append(f"- \"{q['quote']}\"")
    if not quote_lines:
        quote_lines.append("- No quotes available.")

    # Key observation grounded in data.
    if fee_confusion.get("has_issue"):
        key_observation = (
            f"Key observation: Subscription/payment confusion appears in {fee_confusion.get('count', 0)} "
            f"of {fee_confusion.get('total_reviews', total)} reviews ({fee_confusion.get('percent', 0)}%), "
            f"making billing clarity the most urgent trust issue."
        )
    else:
        key_observation = (
            f"Key observation: {negative} of {total} reviews were negative. "
            "No recurring subscription/payment confusion was detected in the current review set."
        )

    # Recommendations grounded in observed themes/issues.
    recommendations = _build_recommendations(top_themes, fee_confusion)

    source_label = "Demonstration dataset (sample data)" if is_demo else "Customer review dataset"
    text = f"""# Weekly Product Pulse ({week_label})

**Dataset source:** {source_label}
**Reporting period:** Last 84 days

## Top themes
{chr(10).join(theme_lines)}

## {quote_label}
{chr(10).join(quote_lines)}

## Key observation
{key_observation}

## Product recommendations
{chr(10).join(recommendations)}
"""
    return text.strip()


def _build_recommendations(top_themes: pd.DataFrame, fee_confusion: Dict) -> List[str]:
    """Create 3 practical recommendations based on the analysis."""
    recs: List[str] = []

    if fee_confusion.get("has_issue"):
        recs.append(
            "- Clarify billing: show plan price, renewal date, and charge history in one easy screen."
        )
        recs.append(
            "- Add a plain-language subscription help flow for cancel/refund questions before checkout."
        )
    else:
        recs.append(
            "- Monitor new reviews weekly for emerging billing or trust issues."
        )
        recs.append(
            "- Improve the most-mentioned theme with a small UX fix and measure review sentiment next week."
        )

    # Add a theme-based recommendation.
    theme_text = " ".join(top_themes["theme_name"].astype(str).tolist()).lower() if isinstance(top_themes, pd.DataFrame) and not top_themes.empty else ""
    if "voice" in theme_text or "accuracy" in theme_text:
        recs.append("- Improve voice recognition quality, especially for accents and noisy environments.")
    elif "performance" in theme_text or "crash" in theme_text:
        recs.append("- Prioritize stability fixes for crashes and slow responses reported by users.")
    else:
        recs.append("- Prioritize the top recurring theme and track supporting review count each week.")

    # Ensure exactly 3 recommendations.
    while len(recs) < 3:
        recs.append("- Review the top negative feedback and assign one owner for follow-up.")
    return recs[:3]


def _generate_with_openai(
    top_themes: pd.DataFrame,
    quotes: List[Dict],
    fee_confusion: Dict,
    reviews_df: pd.DataFrame,
) -> str:
    """Optional OpenAI wording. The facts still come from our analysis."""
    from openai import OpenAI

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    theme_summary = top_themes.to_dict(orient="records") if isinstance(top_themes, pd.DataFrame) else []
    quote_texts = [q["quote"] for q in quotes[:3]]
    fee_summary = {
        "has_issue": fee_confusion.get("has_issue"),
        "count": fee_confusion.get("count"),
        "total_reviews": fee_confusion.get("total_reviews"),
        "percent": fee_confusion.get("percent"),
    }

    prompt = f"""
Write a Weekly Product Pulse in markdown using ONLY these facts.
Do not invent issues or quotes. Maximum 250 words.

Facts:
- total_reviews: {len(reviews_df) if reviews_df is not None else 0}
- top_themes: {theme_summary}
- real_customer_quotes: {quote_texts}
- fee_confusion: {fee_summary}

Required sections:
# Weekly Product Pulse (<date>)
## Top themes
## Real customer quotes
## Key observation
## Product recommendations (exactly 3 bullets)

Rules:
- Use the real quotes exactly as given.
- Keep language factual and clear.
- If fee confusion is not supported, say so.
""".strip()

    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "You write concise, factual product reports grounded in provided evidence."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
    )
    return response.choices[0].message.content.strip()


def _word_count(text: str) -> int:
    """Count words in a string."""
    return len([w for w in text.replace("\n", " ").split(" ") if w.strip()])


def _enforce_word_limit(text: str, max_words: int) -> str:
    """Trim text to a maximum word count."""
    words = text.split()
    if len(words) <= max_words:
        return text
    return " ".join(words[:max_words]) + "..."
