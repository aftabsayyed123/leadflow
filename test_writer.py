from writer import Draft, check_draft, parse_draft


def test_valid_json_becomes_a_draft():
    draft = parse_draft('{"subject": "Hello Priya", "body": "Thanks for reaching out about lead qualification."}')
    assert draft.subject == "Hello Priya"


def test_bad_drafts_are_rejected():
    assert parse_draft("not json") is None
    assert parse_draft('{"subject": "Hi"}') is None
    assert parse_draft('{"subject": "' + "x" * 81 + '", "body": "' + "y" * 30 + '"}') is None


def test_promises_and_links_are_flagged():
    draft = Draft(subject="Guaranteed results", body="We guarantee 100% accuracy, see http://example.com for more.")
    problems = check_draft(draft)
    assert any("guarantee" in p for p in problems)
    assert any("link" in p.lower() for p in problems)


def test_clean_draft_has_no_problems():
    assert check_draft(Draft(subject="Next steps", body="Could we book a 20-minute call this week?")) == []
