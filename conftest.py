import pytest


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    """Tests never call a real model or write into the project's data folder."""
    monkeypatch.setenv("LLM_MODE", "fake")
    monkeypatch.delenv("CRM_WEBHOOK_URL", raising=False)
    import crm
    monkeypatch.setattr(crm, "OUTBOX", tmp_path / "crm_outbox.jsonl")
