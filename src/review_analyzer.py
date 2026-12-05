"""
review_analyzer.py

This module handles the main review analysis for VoiceCare:
- cleaning text
- sentiment analysis
- clustering reviews into themes
- finding top themes
- extracting real customer quotes
- detecting subscription/payment confusion
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer

from src.rag_pipeline import ReviewRAG


# Small word lists for a beginner-friendly sentiment scorer.
# This keeps the project simple and avoids extra model downloads.
POSITIVE_WORDS = {
    "good", "great", "excellent", "amazing", "love", "helpful", "fast", "easy",
    "clean", "smooth", "useful", "best", "happy", "convenient", "accurate",
    "natural", "professional", "impressed", "reliable", "resolved", "like",
}

NEGATIVE_WORDS = {
    "bad", "poor", "confusing", "charged", "charge", "double", "refund", "cancel",
    "canceled", "cancelled", "slow", "crash", "crashes", "issue", "problem",
    "frustrating", "disappointing", "unclear", "misleading", "failed", "wrong",
    "hard", "difficult", "pending", "deducted", "broken", "noise",
}

# Keywords that suggest subscription/payment confusion.
FEE_CONFUSION_KEYWORDS = [
    "charge", "charged", "charging", "billing", "bill", "payment", "paid",
    "subscription", "subscribe", "cancel", "canceled", "cancelled", "renewal",
    "refund", "invoice", "price", "pricing", "plan", "fee", "double charged",
    "pending charge", "deducted", "trial",
]


def clean_review_text(text: str) -> str:
    """Clean review text so analysis is more consistent."""
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return ""

    text = str(text)
    text = text.lower()
    text = re.sub(r"http\S+|www\.\S+", " ", text)  # remove links
    text = re.sub(r"[^a-z0-9\s']", " ", text)  # keep letters/numbers/spaces
    text = re.sub(r"\s+", " ", text).strip()
    return text


def analyze_sentiment(text: str) -> Tuple[str, float]:
    """
    Simple sentiment analysis.

    Returns:
        label: Positive, Negative, or Neutral
        score: number from -1 (negative) to 1 (positive)
    """
    cleaned = clean_review_text(text)
    if not cleaned:
        return "Neutral", 0.0

    words = cleaned.split()
    pos = sum(1 for w in words if w in POSITIVE_WORDS)
    neg = sum(1 for w in words if w in NEGATIVE_WORDS)

    # Small extra signal: ratings are handled separately in the UI; this is text-based.
    total = pos + neg
    if total == 0:
        return "Neutral", 0.0

    score = (pos - neg) / total
    if score > 0.15:
        return "Positive", score
    if score < -0.15:
        return "Negative", score
    return "Neutral", score


def prepare_reviews(df: pd.DataFrame, source_name: str = "") -> pd.DataFrame:
    """Make sure the reviews DataFrame has the columns we need."""
    data = df.copy()

    # Try to find a review text column if the name is different.
    if "review_text" not in data.columns:
        for candidate in ["content", "review", "text", "comment"]:
            if candidate in data.columns:
                data = data.rename(columns={candidate: "review_text"})
                break

    if "review_text" not in data.columns:
        raise ValueError("CSV must contain a 'review_text' column.")

    # Create optional columns when missing.
    if "rating" not in data.columns:
        data["rating"] = np.nan
    if "date" not in data.columns:
        data["date"] = ""
    if "review_id" not in data.columns:
        data["review_id"] = [f"REV-{i+1:04d}" for i in range(len(data))]

    data["review_text"] = data["review_text"].fillna("").astype(str)
    data = data[data["review_text"].str.strip() != ""].copy()

    # Remove duplicate reviews (same text + date + rating when available).
    dup_subset = [c for c in ["review_text", "date", "rating"] if c in data.columns]
    data = data.drop_duplicates(subset=dup_subset, keep="first").copy()

    # Validate and normalize dates.
    data["date_parsed"] = pd.to_datetime(data["date"], errors="coerce")
    data["date_valid"] = data["date_parsed"].notna()
    # Keep ISO date string for valid dates.
    data.loc[data["date_valid"], "date"] = data.loc[data["date_valid"], "date_parsed"].dt.strftime("%Y-%m-%d")

    # Filter to last 84 days when we have valid dates.
    # For demo data, we still enforce the rule but the demo CSV is kept recent.
    valid_dates = data[data["date_valid"]].copy()
    if not valid_dates.empty:
        cutoff = pd.Timestamp(datetime.now().date() - timedelta(days=84))
        recent = valid_dates[valid_dates["date_parsed"] >= cutoff].copy()
        # If some rows have invalid dates, keep them only when there are no valid dates at all.
        invalid = data[~data["date_valid"]].copy()
        if not recent.empty:
            data = pd.concat([recent, invalid], ignore_index=True)
        else:
            # No recent dated reviews; keep invalid-date rows but do not pass off old dated rows as recent.
            data = invalid.copy()
    else:
        # No parseable dates; keep rows but they cannot be treated as recent dated insights.
        data = data.copy()

    data = data.reset_index(drop=True)

    # Mark demonstration data clearly.
    source_text = str(source_name).lower()
    is_demo = "demo" in source_text or "sample" in source_text or "demonstration" in source_text
    if "source" in data.columns:
        is_demo = is_demo or data["source"].astype(str).str.lower().str.contains("demo|sample|demonstration").any()
    data["data_origin"] = "Demonstration data" if is_demo else "User-provided data"

    # Add cleaned text and sentiment.
    data["clean_text"] = data["review_text"].apply(clean_review_text)
    sentiments = data["review_text"].apply(analyze_sentiment)
    data["sentiment"] = sentiments.apply(lambda x: x[0])
    data["sentiment_score"] = sentiments.apply(lambda x: x[1])

    # Keep rating numeric when possible.
    data["rating"] = pd.to_numeric(data["rating"], errors="coerce")
    # Drop helper columns not needed
    data = data.drop(columns=["date_parsed"], errors="ignore")
    return data


def cluster_reviews(df: pd.DataFrame, max_clusters: int = 5) -> Tuple[pd.DataFrame, Dict[int, str]]:
    """
    Group reviews into up to 5 themes using TF-IDF + KMeans.

    Returns:
        df_with_themes: original data with theme_id and theme_name
        theme_labels: mapping of theme_id -> theme_name
    """
    data = df.copy()
    if data.empty:
        data["theme_id"] = []
        data["theme_name"] = []
        return data, {}

    texts = data["clean_text"].fillna("").astype(str).tolist()
    non_empty = [t for t in texts if t.strip()]
    if len(non_empty) < 2:
        data["theme_id"] = 0
        label = _label_theme_from_texts(texts)
        data["theme_name"] = label
        return data, {0: label}

    # Use TF-IDF to convert text into numeric features.
    vectorizer = TfidfVectorizer(stop_words="english", max_features=1000)
    X = vectorizer.fit_transform(texts)

    # Choose a safe number of clusters.
    n_clusters = min(max_clusters, len(data))
    n_clusters = max(2, n_clusters) if len(data) >= 2 else 1
    # KMeans cannot have more clusters than samples.
    n_clusters = min(n_clusters, len(data))

    # If there are very few reviews, reduce clusters.
    if len(data) < max_clusters:
        n_clusters = min(n_clusters, max(2, len(data)))

    model = KMeans(n_clusters=n_clusters, n_init=10, random_state=42)
    labels = model.fit_predict(X)
    data["theme_id"] = labels

    # Build human-readable theme names from top terms.
    terms = vectorizer.get_feature_names_out()
    theme_labels: Dict[int, str] = {}
    for theme_id in sorted(set(labels)):
        center = model.cluster_centers_[theme_id]
        top_indices = center.argsort()[::-1][:4]
        top_terms = [terms[i] for i in top_indices if center[i] > 0]
        name = _format_theme_name(top_terms, data[data["theme_id"] == theme_id])
        theme_labels[int(theme_id)] = name

    # Merge semantically similar clusters by normalized name (e.g. billing confusion variants).
    # This prevents duplicate themes like "Subscription & Billing Confusion (2)".
    merged_labels: Dict[int, str] = {}
    for theme_id, name in theme_labels.items():
        merged_labels[int(theme_id)] = _normalize_theme_name(name)

    data["theme_name"] = data["theme_id"].map(merged_labels)

    # If merging created too many distinct themes (should not happen) or we want to be safe,
    # keep at most 5 distinct themes by folding smallest into "Other feedback".
    unique_names = list(data["theme_name"].value_counts().index)
    if len(unique_names) > max_clusters:
        keep = set(unique_names[:max_clusters])
        data["theme_name"] = data["theme_name"].where(data["theme_name"].isin(keep), "Other feedback")

    final_labels = {int(k): v for k, v in merged_labels.items()}
    return data, final_labels


def _normalize_theme_name(name: str) -> str:
    """Normalize theme names so semantically similar clusters merge."""
    base = str(name).strip()
    # Remove duplicate suffixes like " (2)".
    base = re.sub(r"\s*\(\d+\)\s*$", "", base).strip()
    lower = base.lower()
    billing_signals = ["billing", "subscription", "payment", "charge", "refund", "cancel", "pricing", "invoice"]
    if any(s in lower for s in billing_signals):
        return "Subscription & Billing Confusion"
    return base


def _format_theme_name(top_terms: List[str], theme_df: pd.DataFrame) -> str:
    """Turn top terms into a friendly theme label."""
    # Only label as billing confusion when a clear share of the cluster is billing-related.
    billing_words = ["charge", "charged", "billing", "payment", "subscription", "refund", "cancel", "price", "invoice"]
    texts = theme_df["clean_text"].astype(str).tolist()
    total_texts = max(len(texts), 1)
    billing_review_count = sum(1 for t in texts if any(w in t.split() for w in billing_words))
    if billing_review_count / total_texts >= 0.4:
        return "Subscription & Billing Confusion"

    if not top_terms:
        return "General Feedback"

    # Use up to 3 terms for a short label.
    pretty = ", ".join(term.replace("_", " ") for term in top_terms[:3])
    return f"Feedback about {pretty}"


def _label_theme_from_texts(texts: List[str]) -> str:
    """Fallback theme label when clustering is not possible."""
    blob = " ".join(texts)
    if any(word in blob for word in ["charge", "billing", "payment", "subscription", "refund"]):
        return "Subscription & Billing Confusion"
    return "General Feedback"


def get_top_themes(df: pd.DataFrame, top_n: int = 3) -> pd.DataFrame:
    """Return the top themes by number of reviews."""
    if df.empty or "theme_name" not in df.columns:
        return pd.DataFrame(columns=["theme_name", "review_count", "negative_count", "avg_rating"])

    grouped = (
        df.groupby("theme_name")
        .agg(
            review_count=("review_text", "count"),
            negative_count=("sentiment", lambda s: (s == "Negative").sum()),
            avg_rating=("rating", "mean"),
        )
        .reset_index()
        .sort_values(["review_count", "negative_count"], ascending=False)
        .head(top_n)
    )
    grouped["avg_rating"] = grouped["avg_rating"].round(2)
    return grouped


def extract_genuine_quotes(df: pd.DataFrame, n: int = 3, theme_name: str | None = None) -> List[Dict]:
    """
    Pick real customer quotes from the data.

    These are actual review texts (not invented). We prefer reviews that are
    clear and not too short.
    """
    data = df.copy()
    if data.empty:
        return []

    if theme_name:
        data = data[data["theme_name"] == theme_name]

    if data.empty:
        data = df.copy()

    # Prefer medium-length reviews that are easier to read in a report.
    data["quote_len"] = data["review_text"].astype(str).str.len()
    data = data[(data["quote_len"] >= 40) & (data["quote_len"] <= 260)].copy()
    if data.empty:
        data = df.copy()
        data["quote_len"] = data["review_text"].astype(str).str.len()

    # Pick a mix: include negative/neutral evidence when available.
    data = data.sort_values(["sentiment_score", "quote_len"], ascending=[True, True])

    quotes: List[Dict] = []
    used = set()
    # First pass: try to get varied sentiment.
    for sentiment in ["Negative", "Neutral", "Positive"]:
        subset = data[data["sentiment"] == sentiment] if "sentiment" in data.columns else data
        for _, row in subset.iterrows():
            text = str(row["review_text"]).strip()
            if text in used:
                continue
            used.add(text)
            quotes.append(_quote_row(row))
            break
        if len(quotes) >= n:
            break

    # Fill remaining slots.
    if len(quotes) < n:
        for _, row in data.iterrows():
            text = str(row["review_text"]).strip()
            if text in used:
                continue
            used.add(text)
            quotes.append(_quote_row(row))
            if len(quotes) >= n:
                break

    return quotes[:n]


def _quote_row(row: pd.Series) -> Dict:
    """Format a review row as a quote dictionary."""
    return {
        "quote": str(row.get("review_text", "")).strip(),
        "rating": row.get("rating"),
        "date": row.get("date", ""),
        "sentiment": row.get("sentiment", "Neutral"),
        "theme_name": row.get("theme_name", "General Feedback"),
    }


def detect_fee_confusion(df: pd.DataFrame, rag: ReviewRAG | None = None) -> Dict:
    """
    Find reviews that suggest subscription/payment confusion.

    Returns a dictionary with counts, evidence, and issue categories.
    """
    if df.empty:
        return {
            "has_issue": False,
            "count": 0,
            "total_reviews": 0,
            "percent": 0.0,
            "evidence": [],
            "keywords_found": [],
            "categories": [],
            "matching_reviews": pd.DataFrame(),
        }

    data = df.copy()
    pattern = "|".join(re.escape(k) for k in FEE_CONFUSION_KEYWORDS)
    text_lower = data["review_text"].astype(str).str.lower()
    mask = text_lower.str.contains(pattern, na=False)
    matches = data[mask].copy()

    # Collect which keywords appeared (for transparency).
    keywords_found = [kw for kw in FEE_CONFUSION_KEYWORDS if text_lower.str.contains(re.escape(kw), na=False).any()]

    # Use RAG to retrieve relevant fee-confusion evidence.
    evidence_rows: List[Dict] = []
    seen_texts = set()
    if rag is not None:
        retrieved = rag.retrieve(
            "subscription billing charge payment refund cancel invoice price confusion duplicate charge renewal",
            top_k=8,
        )
        for item in retrieved:
            lower = item.text.lower()
            if not any(kw in lower for kw in FEE_CONFUSION_KEYWORDS):
                continue
            if lower in seen_texts:
                continue
            seen_texts.add(lower)
            evidence_rows.append(_evidence_row_from_rag(item, data))

    # Fallback: use matching rows directly if RAG found nothing.
    if not evidence_rows:
        for idx, row in matches.head(8).iterrows():
            evidence_rows.append(_evidence_row_from_df_row(row, idx))

    # Categorize fee issues (do not combine without evidence).
    categories = _categorize_fee_issues(matches)

    count = int(len(matches))
    total = int(len(data))
    percent = (count / total * 100) if total else 0.0
    # "Recurring" requires sufficient support (at least 2 matching reviews).
    is_recurring = count >= 2
    has_issue = count > 0

    return {
        "has_issue": has_issue,
        "is_recurring": is_recurring,
        "count": count,
        "total_reviews": total,
        "percent": round(percent, 1),
        "evidence": evidence_rows[:8],
        "keywords_found": keywords_found[:12],
        "categories": categories,
        "matching_reviews": matches,
    }


def _evidence_row_from_df_row(row: pd.Series, idx: object) -> Dict:
    return {
        "review_id": str(row.get("review_id", idx)),
        "quote": str(row.get("review_text", "")),
        "rating": row.get("rating"),
        "date": row.get("date", ""),
        "similarity": None,
    }


def _evidence_row_from_rag(item, data: pd.DataFrame) -> Dict:
    # Try to find the original row to get review_id.
    review_id = item.index
    try:
        row = data.iloc[int(item.index)]
        review_id = row.get("review_id", item.index)
    except Exception:
        pass
    return {
        "review_id": str(review_id),
        "quote": item.text,
        "rating": item.rating,
        "date": item.date,
        "similarity": round(item.score, 3),
    }


def _categorize_fee_issues(matches: pd.DataFrame) -> List[Dict]:
    """Split fee-related reviews into evidence-based categories."""
    if matches is None or matches.empty:
        return []

    category_defs = [
        ("Duplicate billing", ["double", "twice", "duplicate", "deducted", "charged again", "two times"]),
        ("Cancellation confusion", ["cancel", "canceled", "cancelled", "cancellation"]),
        ("Renewal / trial charges", ["renewal", "renew", "trial", "auto"]),
        ("Pricing / plan confusion", ["price", "pricing", "plan", "invoice", "amount", "upgrade", "unclear"]),
    ]

    results: List[Dict] = []
    for name, keywords in category_defs:
        cat_rows = []
        for idx, row in matches.iterrows():
            text = str(row.get("review_text", "")).lower()
            if any(kw in text for kw in keywords):
                cat_rows.append({
                    "review_id": str(row.get("review_id", idx)),
                    "quote": str(row.get("review_text", "")),
                    "rating": row.get("rating"),
                    "date": row.get("date", ""),
                })
        if cat_rows:
            # Deduplicate by review_id+quote
            seen = set()
            uniq = []
            for r in cat_rows:
                k = (r["review_id"], r["quote"])
                if k in seen:
                    continue
                seen.add(k)
                uniq.append(r)
            results.append({
                "category": name,
                "count": len(uniq),
                "review_ids": [r["review_id"] for r in uniq],
                "evidence": uniq[:3],
                "recurring": len(uniq) >= 2,
            })

    # Sort by evidence count
    results.sort(key=lambda x: x["count"], reverse=True)
    return results


def build_analysis(df: pd.DataFrame, source_name: str = "") -> Dict:
    """
    Run the full analysis pipeline and return results.

    This is the main function the app calls.
    """
    prepared = prepare_reviews(df, source_name=source_name)
    clustered, theme_labels = cluster_reviews(prepared, max_clusters=5)

    # Build RAG index after cleaning so retrieval uses the same text.
    rag = ReviewRAG()
    rag.build_index(clustered, text_column="clean_text")

    top_themes = get_top_themes(clustered, top_n=3)
    quotes = extract_genuine_quotes(clustered, n=3)
    fee_confusion = detect_fee_confusion(clustered, rag=rag)

    return {
        "reviews": clustered,
        "theme_labels": theme_labels,
        "top_themes": top_themes,
        "quotes": quotes,
        "fee_confusion": fee_confusion,
        "rag": rag,
    }
