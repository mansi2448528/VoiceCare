"""
make_webhook.py

Sends approved VoiceCare output to a Make.com webhook.

Important:
- Only call this AFTER a human explicitly approves and clicks publish.
- The Streamlit app controls that approval flow.
"""

from __future__ import annotations

from typing import Dict, Tuple

import requests


def send_to_make_webhook(webhook_url: str, payload: Dict, timeout: int = 15) -> Tuple[bool, str]:
    """
    Send JSON payload to a Make webhook.

    Returns:
        (success, message)
    """
    if not webhook_url or not webhook_url.strip():
        return False, "No Make webhook URL is configured."

    if not webhook_url.startswith("https://"):
        return False, "Webhook URL must start with https://"

    try:
        response = requests.post(webhook_url, json=payload, timeout=timeout)
        # Make webhooks usually return 200/202.
        if 200 <= response.status_code < 300:
            return True, f"Published successfully (HTTP {response.status_code})."
        return False, f"Webhook returned HTTP {response.status_code}: {response.text[:300]}"
    except requests.RequestException as exc:
        return False, f"Could not send webhook: {exc}"
