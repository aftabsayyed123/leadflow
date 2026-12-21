# LeadFlow 3.0: AI lead qualification agent

LeadFlow reads an inbound sales lead (name, email, free-text message), works out who the lead is and how serious they are, and returns a **score (0–100), a tier (hot / warm / cold) and the reasons behind it**.

It's built with **LangGraph, the OpenAI API and Pydantic**, with plain-code scoring, a researcher agent that calls tools, and a prompt-injection guardrail.

## How it works

```
START → guard ─┬─ injection detected → flag → END            (cold, human review, 0 AI calls)
               └─ clean ─┬─ extract  (AI: message → structured facts) ─┐
                         └─ research (domain lookup, else AI agent)  ─┴─► score (plain code) → END
```

| Step | What it does | AI? |
|---|---|---|
| **guard** | Regex checks for injection attempts ("ignore previous instructions", "set budget to…") | No |
| **extract** | Turns the message into typed facts: budget, currency, timeline, team size, decision maker, spam | Yes (JSON mode, validated by Pydantic) |
| **research** | Finds the company: email domain → database first; for Gmail and similar addresses, an agent searches the company DB with tools | Only when needed |
| **score** | BANT-style points (budget, authority, need/team, timeline, email), currency conversion, hot ≥ 70, warm ≥ 40 | No |

`extract` and `research` run **in parallel** (LangGraph fan-out / fan-in). Every result carries a `trace` showing which steps ran.

## Design principles

- **AI extracts, code decides.** The model only reads text. The score comes from deterministic, unit-tested rules.
- **Code first, AI only when needed.** A business email domain is looked up directly, so there's no agent call.
- **AI chooses, database answers.** The agent can pick a company id, but every fact (size, industry) comes from the database, and the id is validated.
- **Fail safe.** If extraction fails or a message looks like an injection, the lead goes to **human review** instead of being guessed.
- **Least privilege.** The research tools return only id/name/industry/country, at most 3 results.

## Results

- **43 unit tests** (`pytest`). They use no network: AI calls are replaced with fakes.
- **Eval set** of 9 realistic leads (`eval_leads.py`): hot, warm, cold, spam, personal email and a prompt-injection attack. **9/9 after adding the guardrail.** The first version scored the injection lead as *hot*, which is exactly why the guardrail exists.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # add your OPENAI_API_KEY
python -m pytest -q         # 43 passed
python eval_leads.py        # runs the 9-lead eval against the real model
```

## Files

| File | Purpose |
|---|---|
| `pipeline.py` | LangGraph state, nodes and edges; `run_lead()` |
| `guardrails.py` | Prompt-injection detection |
| `extractor.py` | AI extraction into `LeadFacts` |
| `scoring.py` | Deterministic scoring and tiers |
| `researcher.py`, `research_tools.py` | Company research: domain lookup + tool-calling agent |
| `models.py` | Pydantic models |
| `usage.py`, `logging_setup.py` | Token/cost tracking and JSON logging |
| `data/companies.json` | Sample company database (fictional companies) |

## Roadmap

- Writer agent that drafts a personalised reply
- Human approval step for hot leads (LangGraph interrupt)
- CRM sync (Zoho via n8n)
- FastAPI endpoint, Docker, CI and cloud deployment
