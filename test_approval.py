import json

import httpx
import pytest
from langgraph.types import Command

import crm
import pipeline as pl
from models import LeadInput

HOT = LeadInput(name="Priya Nair", email="priya@brightcart.in",
                message="I'm Head of Operations at Brightcart, about 60 people. We want this live this month. Budget $10,000.")
WARM = LeadInput(name="Sara Khan", email="sara@pixelmint.agency",
                 message="Marketing manager at a 15-person agency, next quarter. My director signs off.")
COLD = LeadInput(name="Neha", email="neha@yahoo.co.in", message="Just exploring, maybe next year.")


def config(lead_id):
    return {"configurable": {"thread_id": lead_id}}


def outbox_rows():
    if not crm.OUTBOX.exists():
        return []
    return [json.loads(line) for line in crm.OUTBOX.read_text().splitlines()]


def start(lead, lead_id):
    graph = pl.build_graph()
    result = pl.run_lead(lead, lead_id=lead_id, app_graph=graph)
    return graph, result


def test_hot_lead_pauses_with_a_draft_and_sends_nothing_yet():
    graph, result = start(HOT, "hot-1")
    assert result["qualification"]["tier"] == "hot"
    assert result["draft"]["subject"]
    assert "__interrupt__" in result
    assert graph.get_state(config("hot-1")).next == ("approval",)
    assert outbox_rows() == []


def test_approve_sends_the_ai_draft_to_the_crm():
    graph, result = start(HOT, "hot-2")
    final = graph.invoke(Command(resume={"action": "approve", "reviewer": "aftab"}), config("hot-2"))
    rows = outbox_rows()
    assert final["trace"][-2:] == ["approval", "crm"]
    assert rows[0]["stage"] == "contacted"
    assert rows[0]["reply"] == result["draft"]
    assert rows[0]["approved_by"] == "aftab"


def test_edit_sends_the_human_version():
    graph, _ = start(HOT, "hot-3")
    graph.invoke(Command(resume={"action": "edit", "subject": "Quick call?", "body": "Hi Priya, could we talk on Thursday about your lead process?"}),
                 config("hot-3"))
    assert outbox_rows()[0]["reply"]["subject"] == "Quick call?"


@pytest.mark.parametrize("decision", [
    {"action": "reject"},
    {"action": "send it anyway"},
    "approve",
    {"action": "edit", "subject": "", "body": "x"},
])
def test_reject_and_anything_invalid_send_nothing(decision):
    graph, _ = start(HOT, "hot-4")
    final = graph.invoke(Command(resume=decision), config("hot-4"))
    assert final["decision"]["action"] == "reject"
    assert outbox_rows() == []


def test_warm_lead_goes_to_nurture_without_an_email():
    _, result = start(WARM, "warm-1")
    assert result["qualification"]["tier"] == "warm"
    assert result["trace"][-1] == "nurture"
    assert outbox_rows()[0]["stage"] == "nurture"
    assert "reply" not in outbox_rows()[0]


def test_cold_lead_ends_without_crm():
    _, result = start(COLD, "cold-1")
    assert result["trace"][-1] == "score"
    assert outbox_rows() == []


def test_crm_failure_keeps_a_copy(monkeypatch):
    monkeypatch.setenv("CRM_WEBHOOK_URL", "https://example.invalid/webhook")

    def broken_post(*args, **kwargs):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(crm.httpx, "post", broken_post)
    assert crm.send_to_crm({"lead_id": "x"}) == "failed"
    assert outbox_rows()[0]["delivery"] == "failed"


def test_crm_webhook_success(monkeypatch):
    monkeypatch.setenv("CRM_WEBHOOK_URL", "https://example.invalid/webhook")
    monkeypatch.setenv("CRM_WEBHOOK_SECRET", "s3cret")
    seen = {}

    def ok_post(url, json, timeout, headers):
        seen.update(headers=headers, timeout=timeout)
        return httpx.Response(200, request=httpx.Request("POST", url))
    monkeypatch.setattr(crm.httpx, "post", ok_post)
    assert crm.send_to_crm({"lead_id": "x"}) == "webhook"
    assert seen["headers"]["X-Webhook-Secret"] == "s3cret"
    assert seen["timeout"] == 30


def test_demo_emails_go_to_the_test_recipient(monkeypatch):
    monkeypatch.setenv("EMAIL_TEST_RECIPIENT", "me@example.com")
    graph, _ = start(HOT, "hot-5")
    graph.invoke(Command(resume={"action": "approve"}), config("hot-5"))
    row = outbox_rows()[0]
    assert row["send_to"] == "me@example.com" and row["email"] == HOT.email   # CRM keeps the real lead email
