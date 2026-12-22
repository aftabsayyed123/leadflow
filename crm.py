"""Hands qualified leads to the CRM.

If CRM_WEBHOOK_URL is set, the payload is POSTed to it (an n8n webhook that creates the lead in
Zoho CRM and sends the approved email). Otherwise it is appended to data/crm_outbox.jsonl, which
is handy for local runs and is git-ignored because it holds customer data.
"""
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx

logger = logging.getLogger("leadflow.crm")
OUTBOX = Path(os.getenv("CRM_OUTBOX", "data/crm_outbox.jsonl"))


def _append_outbox(payload: dict) -> None:
    OUTBOX.parent.mkdir(parents=True, exist_ok=True)
    with OUTBOX.open("a", encoding="utf-8") as file:
        file.write(json.dumps(payload) + "\n")


def send_to_crm(payload: dict) -> str:
    payload = {**payload, "sent_at": datetime.now(timezone.utc).isoformat()}
    url = os.getenv("CRM_WEBHOOK_URL")
    if not url:
        _append_outbox(payload)
        return "outbox"
    try:
        # n8n answers only after Zoho CRM and Gmail have finished, so allow it time; an error there comes back as 5xx
        response = httpx.post(url, json=payload, timeout=30,
                              headers={"X-Webhook-Secret": os.getenv("CRM_WEBHOOK_SECRET", "")})
        response.raise_for_status()
        return "webhook"
    except httpx.HTTPError as error:
        logger.warning("crm_webhook_failed", extra={"lead_id": payload.get("lead_id"), "error": type(error).__name__})
        _append_outbox({**payload, "delivery": "failed"})     # keep a copy so nothing is lost
        return "failed"
