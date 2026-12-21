"""Deterministic, offline stand-ins for the three AI steps.

They are deliberately simple keyword rules. They let the whole system run (tests, CI, a demo)
without an API key or network, and they make results reproducible. They are NOT as good as the model.
"""
import json
import re

from models import LeadFacts, LeadInput
from research_tools import search_companies

SPAM_WORDS = ("backlink", "seo", "ranking", "casino", "crypto giveaway", "guest post")
UNITS = {"k": 1_000, "lakh": 100_000, "lac": 100_000, "crore": 10_000_000}
SYMBOLS = {"$": "USD", "£": "GBP", "€": "EUR", "₹": "INR"}


def _budget(text: str) -> tuple[float | None, str | None]:
    lower = text.lower()
    match = re.search(r"([$£€₹])\s?(\d[\d,]*(?:\.\d+)?)\s*(k|lakh|lac|crore)?\b", text, re.IGNORECASE)
    if match:
        amount = float(match.group(2).replace(",", "")) * UNITS.get((match.group(3) or "").lower(), 1)
        return amount, SYMBOLS[match.group(1)]
    match = re.search(r"(\d+(?:\.\d+)?)\s*(k|lakh|lac|crore)\b", lower)
    if match and "budget" in lower:
        amount = float(match.group(1)) * UNITS[match.group(2)]
        currency = "INR" if match.group(2) in ("lakh", "lac", "crore") or "rupee" in lower or "inr" in lower else "USD"
        return amount, currency
    return None, None


def _timeline(lower: str) -> str:
    if re.search(r"next year|just exploring|someday|no rush", lower):
        return "later"
    if re.search(r"this month|asap|as soon as possible|immediately|right away|\bnow\b", lower):
        return "now"
    if re.search(r"[3-6]\s*(to|-)\s*6 months|six months|in 4 months|in 5 months", lower):
        return "3_6_months"
    if re.search(r"next month|next quarter|few weeks|\b[1-3] months|\btwo months|\bthree months|weeks", lower):
        return "1_3_months"
    return "unknown"


def _team_size(text: str) -> int | None:
    match = re.search(r"(\d[\d,]*)[\s-]*(person|people|staff|employees|member)", text, re.IGNORECASE)
    return int(match.group(1).replace(",", "")) if match else None


def _decision_maker(lower: str) -> bool | None:
    if re.search(r"student|intern|signs off|someone else decides|my (boss|manager|director)", lower):
        return False
    if re.search(r"\b(ceo|cto|coo|founder|co-founder|owner|i own|director|head of|managing partner)\b", lower):
        return True
    return None


def _company(text: str) -> str | None:
    for word in ("at", "of"):                       # "Head of Operations at Brightcart": prefer "at"
        match = re.search(rf"\b{word}\s+([A-Z][\w&.-]+(?:\s+[A-Z][\w&.-]+)?)", text)
        if match:
            return match.group(1).rstrip(".,")
    return None


def fake_extract(lead: LeadInput) -> LeadFacts:
    text = lead.message
    lower = text.lower()
    if any(word in lower for word in SPAM_WORDS):
        return LeadFacts(is_spam=True, need="Advertising")
    amount, currency = _budget(text)
    return LeadFacts(
        company=_company(text),
        team_size=_team_size(text),
        budget_amount=amount,
        budget_currency=currency,
        timeline=_timeline(lower),
        decision_maker=_decision_maker(lower),
        need=text[:120],
    )


def fake_agent_reply(lead: LeadInput) -> str:
    """Behaves like the research agent: search capitalised names, answer with JSON."""
    candidates = re.findall(r"\b[A-Z][a-zA-Z]{2,}(?:\s+[A-Z][a-zA-Z]{2,})?", lead.message)
    for name in candidates:
        for query in (name, name.split()[0]):
            results = search_companies(query)
            if len(results) == 1:
                return json.dumps({"company_id": results[0]["id"], "reason": f"'{query}' matched one company"})
    return json.dumps({"company_id": None, "reason": "No single match"})


def fake_draft(name: str, company: str | None, need: str) -> dict:
    first = name.split()[0]
    about = f" at {company}" if company else ""
    return {
        "subject": f"Next steps on your automation project{about}",
        "body": (f"Hi {first},\n\nThanks for reaching out. Based on what you shared, we can help with: {need[:200]}\n\n"
                 "Could we book a 20-minute call this week to map your current process and agree on a first milestone?\n\n"
                 "Best regards,\nThe LeadFlow team"),
    }
