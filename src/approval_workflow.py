"""
approval_workflow.py

Helpers for the human approval step in VoiceCare.

This makes sure:
- outputs are reviewed before publishing
- approval is explicit
- the payload is clear and structured
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Tuple

import pandas as pd


def build_publish_payload(
    pulse_text: str,
    fee_explainer_text: str,
    analysis: Dict,
    approved_by: str = "Human reviewer",
    source_name: str = "uploaded_reviews",
) -> Dict:
    """Create the JSON payload that will be sent to Make (or downloaded)."""
    reviews_df = analysis.get("reviews", pd.DataFrame())
    fee_confusion = analysis.get("fee_confusion", {})
    top_themes = analysis.get("top_themes", pd.DataFrame())

    return {
        "app": "VoiceCare",
        "event": "weekly_product_pulse_approved",
        "approved_at_utc": datetime.now(timezone.utc).isoformat(),
        "approved_by": approved_by,
        "source_name": source_name,
        "summary": {
            "total_reviews": int(len(reviews_df)) if isinstance(reviews_df, pd.DataFrame) else 0,
            "top_themes": top_themes.to_dict(orient="records") if isinstance(top_themes, pd.DataFrame) else [],
            "fee_confusion_supported": bool(fee_confusion.get("has_issue")),
            "fee_confusion_count": int(fee_confusion.get("count", 0)),
        },
        "weekly_product_pulse": pulse_text,
        "fee_explainer": fee_explainer_text,
    }


def validate_approval(approved_checked: bool, pulse_text: str, fee_explainer_text: str) -> Tuple[bool, str]:
    """Check that the human approval is valid before publishing."""
    if not approved_checked:
        return False, "Please tick the approval checkbox before publishing."
    if not pulse_text.strip():
        return False, "Weekly Product Pulse is empty. Please generate or enter content."
    if not fee_explainer_text.strip():
        return False, "Fee Explainer is empty. Please generate or enter content."
    return True, "Approval looks good."


def validate_payload(payload: Dict) -> Tuple[bool, str]:
    """Validate JSON payload before any external publishing."""
    required = ["app", "event", "approved_at_utc", "approved_by", "weekly_product_pulse", "fee_explainer"]
    for key in required:
        if key not in payload or payload[key] in (None, ""):
            return False, f"Payload is missing required field: {key}"
    if not isinstance(payload.get("summary"), dict):
        return False, "Payload summary is missing or invalid."
    return True, "Payload is valid."
