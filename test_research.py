import pytest

import researcher as rs
from models import LeadInput
from research_tools import search_companies


def lead(email, message="Hello"):
    return LeadInput(name="Test", email=email, message=message)


@pytest.fixture
def no_agent(monkeypatch):
    def must_not_run(lead):
        raise AssertionError("the AI agent must not be called")
    monkeypatch.setattr(rs, "run_agent", must_not_run)


def test_known_business_domain_skips_the_ai(no_agent):
    result = rs.research_company(lead("priya@Brightcart.in"))
    assert result.method == "domain"
    assert result.company.name == "Brightcart"
    assert result.company.employees == 60


def test_personal_email_uses_the_agent(monkeypatch):
    monkeypatch.setattr(rs, "run_agent", lambda lead: '{"company_id": "spicetrail", "reason": "Named in the message"}')
    result = rs.research_company(lead("kavya.k@gmail.com", "I'm the founder of Spicetrail Foods"))
    assert result.method == "search"
    assert result.company.employees == 25


def test_invented_company_id_is_ignored(monkeypatch):
    monkeypatch.setattr(rs, "run_agent", lambda lead: '{"company_id": "made-up-corp", "reason": "Sure"}')
    result = rs.research_company(lead("x@gmail.com"))
    assert result.company is None
    assert result.method == "none"


@pytest.mark.parametrize("reply", [None, "", "Sorry, I could not find it.", '{"company_id": 42}'])
def test_unusable_agent_replies_mean_not_found(monkeypatch, reply):
    monkeypatch.setattr(rs, "run_agent", lambda lead: reply)
    assert rs.research_company(lead("x@gmail.com")).company is None


def test_json_inside_a_code_fence_is_read():
    choice = rs.parse_choice('```json\n{"company_id": "pixelmint", "reason": "Match"}\n```')
    assert choice.company_id == "pixelmint"


def test_search_is_case_insensitive_and_returns_minimum_data():
    results = search_companies("SWIFTLOGIX")
    assert results[0]["id"] == "swiftlogix"
    assert "employees" not in results[0]
    assert "domain" not in results[0]


def test_short_searches_return_nothing():
    assert search_companies("ab") == []


def test_bad_tool_arguments_return_an_error_the_model_can_read():
    assert "error" in rs.run_search_tool("not json")
