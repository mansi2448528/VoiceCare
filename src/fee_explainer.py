"""
fee_explainer.py

Creates a neutral Fee Explainer for VoiceCare.

Important safety rule:
- Only create a fee explainer when reviews show a real fee/subscription issue.
- Never invent an issue.
"""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List


OFFICIAL_OPENAI_LINKS = [
    {
        "title": "What is ChatGPT Plus?",
        "url": "https://help.openai.com/en/articles/6950777-what-is-chatgpt-plus",
    },
    {
        "title": "How do I cancel my ChatGPT Plus subscription?",
        "url": "https://help.openai.com/en/articles/7232895-how-do-i-cancel-my-chatgpt-plus-subscription",
    },
]


def generate_fee_explainer(analysis: Dict) -> Dict:
    """
    Generate a fee explainer based on review evidence.

    Returns a dict with:
        supported: bool
        text: markdown text
        bullets: list of bullet points
        links: official links
        last_checked: date string
        evidence_count: number of supporting reviews
    """
    fee_confusion = analysis.get("fee_confusion", {})
    has_issue = bool(fee_confusion.get("has_issue"))
    count = int(fee_confusion.get("count", 0))
    total = int(fee_confusion.get("total_reviews", 0))
    percent = fee_confusion.get("percent", 0)
    evidence = fee_confusion.get("evidence", [])
    last_checked = datetime.now().strftime("%Y-%m-%d")

    if not has_issue or count == 0:
        text = (
            "No fee or subscription confusion issue was supported by the current reviews. "
            "A fee explainer was not generated because the app must not invent an issue."
        )
        return {
            "supported": False,
            "text": text,
            "bullets": [],
            "links": OFFICIAL_OPENAI_LINKS,
            "last_checked": last_checked,
            "evidence_count": 0,
            "total_reviews": total,
        }

    # Build evidence-based bullets (max 6) directly tied to detected categories.
    bullets: List[str] = []
    bullets.append(
        f"Review evidence: {count} of {total} reviews ({percent}%) mention billing, charges, subscription, or pricing confusion."
    )

    categories = fee_confusion.get("categories", [])
    category_names = {c.get("category") for c in categories}
    evidence_text = " ".join(item.get("quote", "").lower() for item in evidence)

    if "Cancellation confusion" in category_names or any(word in evidence_text for word in ["cancel", "canceled", "cancelled"]):
        bullets.append(
            "Some customers reported confusion around cancellation status or charges they saw around cancellation; review the official cancellation article before replying."
        )
    if "Duplicate billing" in category_names or any(word in evidence_text for word in ["double", "twice", "deducted", "pending"]):
        bullets.append(
            "Some customers reported duplicate or unexpected-looking charges; verify the account's billing history using official support channels before taking action."
        )
    if "Renewal / trial charges" in category_names or any(word in evidence_text for word in ["renewal", "renew", "trial"]):
        bullets.append(
            "Some customers mentioned renewal or trial-related charge confusion; confirm the plan terms and renewal timing in official help documentation."
        )
    if "Pricing / plan confusion" in category_names or any(word in evidence_text for word in ["price", "pricing", "plan", "invoice", "amount"]):
        bullets.append(
            "Some customers said plan pricing or invoice amounts were unclear; share the official plan/pricing help article for clarification."
        )

    # Always include neutral next-step guidance.
    bullets.append(
        "This explainer is based only on review evidence and does not confirm account-specific billing status. A human should verify details before responding to a customer."
    )

    # Keep to maximum 6 bullet points.
    bullets = bullets[:6]

    lines = ["# Fee Explainer (Draft)", "", "## What reviews show"]
    for b in bullets:
        lines.append(f"- {b}")

    lines.extend(["", "## Official OpenAI Help Center links"])
    for link in OFFICIAL_OPENAI_LINKS:
        lines.append(f"- {link['title']}: {link['url']}")

    lines.extend(["", f"**Last checked:** {last_checked}"])
    lines.extend([
        "",
        "_Note: This draft is grounded in customer review evidence and uses neutral language._",
    ])

    return {
        "supported": True,
        "text": "\n".join(lines),
        "bullets": bullets,
        "links": OFFICIAL_OPENAI_LINKS,
        "last_checked": last_checked,
        "evidence_count": count,
        "total_reviews": total,
    }
