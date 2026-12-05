"""
rag_pipeline.py

A simple RAG (Retrieval-Augmented Generation) helper for VoiceCare.

This module does NOT use a big database. Instead it uses:
- TF-IDF to turn review text into numbers
- Cosine similarity to find the most relevant reviews for a question

We use this to "ground" insights in real customer reviews.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


@dataclass
class RetrievedReview:
    """A review picked by the RAG retriever."""

    index: int
    score: float
    text: str
    rating: Optional[float] = None
    date: Optional[str] = None


class ReviewRAG:
    """Small TF-IDF based retriever for review text."""

    def __init__(self) -> None:
        # The vectorizer learns vocabulary from the reviews.
        # stop_words="english" ignores common words like "the" and "is".
        self.vectorizer = TfidfVectorizer(stop_words="english", max_features=5000)
        self.matrix = None
        self.reviews: List[str] = []
        self.metadata: pd.DataFrame = pd.DataFrame()

    def build_index(self, reviews_df: pd.DataFrame, text_column: str = "clean_text") -> None:
        """Build the TF-IDF index from a reviews DataFrame."""
        if reviews_df is None or reviews_df.empty:
            self.matrix = None
            self.reviews = []
            self.metadata = pd.DataFrame()
            return

        # Fill missing text so the vectorizer does not crash.
        self.metadata = reviews_df.reset_index(drop=True).copy()
        self.reviews = self.metadata[text_column].fillna("").astype(str).tolist()

        # If all reviews are empty, there is nothing to index.
        if not any(text.strip() for text in self.reviews):
            self.matrix = None
            return

        self.matrix = self.vectorizer.fit_transform(self.reviews)

    def retrieve(self, query: str, top_k: int = 5) -> List[RetrievedReview]:
        """
        Find the most relevant reviews for a query.

        Args:
            query: The question or theme we want evidence for.
            top_k: How many reviews to return.

        Returns:
            A list of RetrievedReview objects, best match first.
        """
        if self.matrix is None or not self.reviews or not query.strip():
            return []

        query_vec = self.vectorizer.transform([query])
        scores = cosine_similarity(query_vec, self.matrix).flatten()

        # Get indices of the best matches (highest similarity first).
        ranked_indices = scores.argsort()[::-1]

        results: List[RetrievedReview] = []
        for idx in ranked_indices:
            score = float(scores[idx])
            if score <= 0:
                continue

            row = self.metadata.iloc[int(idx)]
            results.append(
                RetrievedReview(
                    index=int(idx),
                    score=score,
                    text=str(row.get("review_text", row.get("clean_text", ""))),
                    rating=_safe_float(row.get("rating")),
                    date=str(row.get("date", "")) if pd.notna(row.get("date")) else None,
                )
            )

            if len(results) >= top_k:
                break

        return results

    def retrieve_for_texts(self, queries: List[str], top_k: int = 5) -> List[RetrievedReview]:
        """Retrieve reviews for several related queries and merge results."""
        seen = set()
        merged: List[RetrievedReview] = []
        for query in queries:
            for item in self.retrieve(query, top_k=top_k):
                key = (item.index, item.text)
                if key in seen:
                    continue
                seen.add(key)
                merged.append(item)

        # Keep the strongest matches first.
        merged.sort(key=lambda x: x.score, reverse=True)
        return merged[:top_k]


def _safe_float(value: object) -> Optional[float]:
    """Convert a value to float when possible."""
    try:
        if value is None or (isinstance(value, float) and pd.isna(value)):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None
