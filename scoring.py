from models import LeadFacts, LeadInput, Qualification

HOT_AT = 70
WARM_AT = 40

# Approximate rates. Update them, or fetch them daily, before relying on them in production.
RATES_TO_USD = {"USD": 1.0, "INR": 0.012, "EUR": 1.08, "GBP": 1.27}

FREE_EMAIL_DOMAINS = {
    "gmail.com", "yahoo.com", "yahoo.co.in", "outlook.com", "hotmail.com",
    "icloud.com", "proton.me", "protonmail.com", "rediffmail.com",
}


def budget_usd(facts: LeadFacts) -> float | None:
    if facts.budget_amount is None:
        return None
    rate = RATES_TO_USD.get(facts.budget_currency or "USD")
    if rate is None:
        return None
    return facts.budget_amount * rate


def budget_points(usd: float | None) -> tuple[int, str]:
    if usd is None:
        return 0, "No budget stated (+0)"
    if usd >= 20_000:
        return 30, f"Budget about ${usd:,.0f} (+30)"
    if usd >= 5_000:
        return 25, f"Budget about ${usd:,.0f} (+25)"
    if usd >= 1_000:
        return 15, f"Budget about ${usd:,.0f} (+15)"
    return 5, f"Small budget about ${usd:,.0f} (+5)"


TIMELINE_POINTS = {
    "now": (25, "Wants to start now (+25)"),
    "1_3_months": (20, "Starting within 3 months (+20)"),
    "3_6_months": (10, "Starting in 3 to 6 months (+10)"),
    "later": (0, "No near-term plans (+0)"),
    "unknown": (5, "Timeline not stated (+5)"),
}


def team_points(team_size: int | None) -> tuple[int, str]:
    if team_size is None:
        return 5, "Team size not stated (+5)"
    if team_size > 50:
        return 20, f"Team of {team_size} (+20)"
    if team_size > 10:
        return 15, f"Team of {team_size} (+15)"
    return 5, f"Small team of {team_size} (+5)"


def decision_points(decision_maker: bool | None) -> tuple[int, str]:
    if decision_maker is True:
        return 15, "Decision maker (+15)"
    if decision_maker is False:
        return 0, "Not the decision maker (+0)"
    return 5, "Decision role unclear (+5)"


def email_points(email: str) -> tuple[int, str]:
    domain = email.rsplit("@", 1)[-1].lower()
    if domain in FREE_EMAIL_DOMAINS:
        return 0, f"Personal email ({domain}) (+0)"
    return 10, f"Business email ({domain}) (+10)"


def tier_for(score: int) -> str:
    if score >= HOT_AT:
        return "hot"
    if score >= WARM_AT:
        return "warm"
    return "cold"


def qualify(lead: LeadInput, facts: LeadFacts) -> Qualification:
    if facts.is_spam:
        return Qualification(score=0, tier="cold", reasons=["Marked as spam"])

    parts = [
        budget_points(budget_usd(facts)),
        TIMELINE_POINTS[facts.timeline],
        team_points(facts.team_size),
        decision_points(facts.decision_maker),
        email_points(lead.email),
    ]
    score = sum(points for points, _ in parts)
    reasons = [reason for _, reason in parts]
    return Qualification(score=score, tier=tier_for(score), reasons=reasons)
