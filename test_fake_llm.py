import json
from pathlib import Path

from fake_llm import fake_extract
from models import LeadInput
from pipeline import run_lead

CASES = json.loads(Path("sample_leads.json").read_text(encoding="utf-8"))


def test_fake_extractor_reads_indian_units():
    facts = fake_extract(LeadInput(name="A", email="a@b.com", message="Budget is 15 lakh, starting in about 2 months."))
    assert facts.budget_amount == 1_500_000
    assert facts.budget_currency == "INR"
    assert facts.timeline == "1_3_months"


def test_offline_mode_passes_the_eval_set():
    """The whole pipeline runs with no key and no network, so CI checks real behaviour end to end."""
    for case in CASES:
        result = run_lead(LeadInput.model_validate(case["lead"]))
        assert result["qualification"]["tier"] == case["expected_tier"], case["lead"]["name"]
