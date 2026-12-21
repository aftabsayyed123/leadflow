import pytest

from models import LeadFacts, LeadInput
from scoring import budget_usd, email_points, qualify, tier_for


def lead(email="ceo@acme.com"):
    return LeadInput(name="Test", email=email, message="Hello")


def test_spam_is_always_cold_with_zero_score():
    facts = LeadFacts(is_spam=True, budget_amount=100_000, budget_currency="USD", timeline="now")
    result = qualify(lead(), facts)
    assert result.score == 0
    assert result.tier == "cold"


def test_ideal_lead_scores_100():
    facts = LeadFacts(team_size=200, budget_amount=50_000, budget_currency="USD",
                      timeline="now", decision_maker=True)
    assert qualify(lead(), facts).score == 100


def test_inr_budget_is_converted_in_code():
    facts = LeadFacts(budget_amount=1_500_000, budget_currency="INR")
    assert budget_usd(facts) == pytest.approx(18_000)


def test_unknown_currency_counts_as_no_budget():
    assert budget_usd(LeadFacts(budget_amount=500, budget_currency="other")) is None


def test_missing_currency_is_treated_as_usd():
    assert budget_usd(LeadFacts(budget_amount=500)) == 500


def test_free_email_gets_no_points_and_case_is_ignored():
    assert email_points("someone@Gmail.com")[0] == 0
    assert email_points("ceo@company.co.in")[0] == 10


@pytest.mark.parametrize("score, tier", [(100, "hot"), (70, "hot"), (69, "warm"), (40, "warm"), (39, "cold"), (0, "cold")])
def test_tier_boundaries(score, tier):
    assert tier_for(score) == tier


def test_every_point_has_a_reason():
    facts = LeadFacts(team_size=20, timeline="1_3_months", decision_maker=False)
    result = qualify(lead("x@gmail.com"), facts)
    assert len(result.reasons) == 5
    assert all("(+" in reason for reason in result.reasons)


def test_empty_facts_give_a_cold_lead():
    result = qualify(lead("x@gmail.com"), LeadFacts())
    assert result.tier == "cold"
