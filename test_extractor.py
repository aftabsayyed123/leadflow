from extractor import parse_facts


def test_valid_json_becomes_facts():
    facts = parse_facts('{"team_size": 60, "budget_amount": 10000, "budget_currency": "USD", "timeline": "now", "need": "Lead qualification"}')
    assert facts.team_size == 60
    assert facts.timeline == "now"


def test_missing_keys_get_safe_defaults():
    facts = parse_facts("{}")
    assert facts.timeline == "unknown"
    assert facts.decision_maker is None
    assert facts.is_spam is False


def test_invalid_outputs_return_none():
    assert parse_facts("not json") is None
    assert parse_facts(None) is None
    assert parse_facts("[1, 2, 3]") is None
    assert parse_facts('{"timeline": "soon"}') is None
    assert parse_facts('{"team_size": -5}') is None
    assert parse_facts('{"budget_amount": 0}') is None
