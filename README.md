# LeadFlow 3.0: AI lead qualification agent

LeadFlow reads an inbound sales lead (name, email, free-text message), works out who the lead is and how serious they are, and returns a **score (0–100), a tier (hot / warm / cold) and the reasons behind it**.

**▶ [Watch the 2:51 demo video](#demo-video)**: it plays right here on this page

Hot leads get an AI-drafted reply that a **human approves, edits or rejects** before anything is sent; approved and warm leads go to the **CRM** (Zoho via an n8n webhook).

It's built with **LangGraph, the OpenAI API, Pydantic and FastAPI**, with plain-code scoring, a researcher agent that calls tools, a prompt-injection guardrail, a durable approval step, Docker and CI.

## Demo video

https://github.com/user-attachments/assets/c195d62c-dd11-4ad5-8a9d-bc3f8b032e31

**What you see (2:51, [download the file](docs/video/leadflow_demo.mp4)):** A real run: website leads go through LeadFlow, a human approves the hot one, and n8n puts it into Zoho CRM and Gmail.

| Time | What you see |
| --- | --- |
| 0:05 | The problem: a sales inbox full of leads, which ones are worth a call? |
| 0:09 | A real-style lead arrives: VP Operations, 300 staff, €25k budget, this quarter |
| 0:25 | The AI only extracts facts and looks up the company; plain code calculates the score, with a reason for every point |
| 0:36 | Hot lead: the AI drafts a personal reply, but nothing is sent until a human approves it |
| 0:41 | I approve, and LeadFlow hands the lead to n8n |
| 0:48 | A warm lead (small clinic, small budget) is saved to the CRM for nurturing: no email, nothing to approve |
| 1:12 | Someone tries to trick the AI into scoring them "hot" |
| 1:27 | It fails: the AI never sets the score, so a 2-person shop with no budget stays cold |
| 1:49 | n8n: approved lead → Zoho CRM → Gmail, every step green |
| 2:03 | Zoho CRM: both leads arrived with Lead Source = LeadFlow, status, score and reasons |
| 2:30 | The approved email arrives (demo emails go to my own inbox, never to real leads) |

## How it works

```
START → guard ─┬─ injection detected → flag → END              (cold, human review, 0 AI calls)
               └─ clean ─┬─ extract  (AI: message → facts) ─┐
                         └─ research (domain, else agent)  ─┴─► score (plain code)
                                                                   ├─ hot  → write (AI draft + checks) → approval ⏸ → crm → END
                                                                   ├─ warm → nurture (CRM, no email) → END
                                                                   └─ cold → END
```

| Step | What it does | AI? |
|---|---|---|
| **guard** | Regex checks for injection attempts ("ignore previous instructions", "set budget to…") | No |
| **extract** | Turns the message into typed facts: budget, currency, timeline, team size, decision maker, spam | Yes (JSON mode, validated by Pydantic) |
| **research** | Finds the company: email domain → database first; for Gmail and similar addresses, an agent searches the company DB with tools | Only when needed |
| **score** | BANT-style points (budget, authority, need/team, timeline, email), currency conversion, hot ≥ 70, warm ≥ 40 | No |
| **write** | Drafts a short reply from the extracted facts only; code then checks it for promises ("guarantee", "100%") and links | Yes |
| **approval** | Pauses with LangGraph `interrupt()`; the state is saved in SQLite, so a pending approval survives restarts | Human |
| **crm / nurture** | POSTs to an n8n webhook (timeout, secret header); on failure keeps a local copy so no lead is lost | No |

`extract` and `research` run **in parallel** (LangGraph fan-out / fan-in). Every result carries a `trace` showing which steps ran.

## Design principles

- **AI extracts, code decides.** The model only reads text. The score comes from deterministic, unit-tested rules.
- **Code first, AI only when needed.** A business email domain is looked up directly, so there's no agent call.
- **AI chooses, database answers.** The agent can pick a company id, but every fact (size, industry) comes from the database, and the id is validated.
- **Fail safe.** If extraction fails or a message looks like an injection, the lead goes to **human review** instead of being guessed.
- **Least privilege.** The research tools return only id/name/industry/country, at most 3 results.
- **Humans approve anything sent to a customer.** Human input is validated like AI input: anything invalid counts as *reject*, so nothing is sent by mistake.
- **Paid work before the pause.** The AI draft is written in the node *before* `interrupt()`, because a resumed node re-runs from its top.

## API

| Method | Path | What |
|---|---|---|
| GET | `/health` | Status, version, LLM mode |
| POST | `/leads` | Process a lead → `awaiting_approval`, `nurture`, `needs_review` or `closed` |
| GET | `/reviews` | Leads waiting for approval |
| GET | `/reviews/{lead_id}` | Lead, score, reasons and the draft |
| POST | `/reviews/{lead_id}` | `{"action": "approve" | "edit" | "reject", "subject", "body", "reviewer"}` (409 if not waiting) |

Everything except `/health` needs the `X-API-Key` header. Every response carries an `X-Request-ID`, and each request is logged as JSON with its AI calls, tokens and cost.

## Offline mode

With `LLM_MODE=fake` (or no API key) the three AI steps use deterministic keyword rules from `fake_llm.py`. Tests, CI and demos then run with **no key, no network and no cost**. Set `OPENAI_API_KEY` to use the real model.

## Results

- **69 tests** (`python -m pytest -q`), all offline. They include API tests, approve / edit / reject flows, invalid human input and restart survival.
- **Eval set** of 9 realistic leads (`eval_leads.py`): hot, warm, cold, spam, personal email and a prompt-injection attack. **9/9 after adding the guardrail.** The first version scored the injection lead as *hot*, which is exactly why the guardrail exists.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # add your OPENAI_API_KEY
python -m pytest -q         # 69 passed
python eval_leads.py        # 9-lead eval (real model if a key is set; never touches the CRM)
uvicorn main:app --reload   # API on http://127.0.0.1:8000/docs
# or: docker compose up -d --build   → http://127.0.0.1:8001
```

## Files

| File | Purpose |
|---|---|
| `pipeline.py` | LangGraph state, nodes and edges; `run_lead()` |
| `main.py`, `store.py` | FastAPI app, API key, request logging; SQLite lead index |
| `writer.py` | AI reply draft + deterministic content checks |
| `crm.py` | n8n/Zoho webhook with fallback outbox |
| `llm.py`, `fake_llm.py` | Model selection; offline stand-ins |
| `guardrails.py` | Prompt-injection detection |
| `extractor.py` | AI extraction into `LeadFacts` |
| `scoring.py` | Deterministic scoring and tiers |
| `researcher.py`, `research_tools.py` | Company research: domain lookup + tool-calling agent |
| `models.py` | Pydantic models |
| `usage.py`, `logging_setup.py` | Token/cost tracking and JSON logging |
| `data/companies.json` | Sample company database (fictional companies) |

## Deploying next to SupportPilot (one EC2 server)

LeadFlow runs as a second Docker project on the SupportPilot server. It has no public port: it joins
SupportPilot's Docker network as `leadflow-api`, and SupportPilot's Caddy serves it with HTTPS at `/leadflow/`.

```bash
git clone https://github.com/aftabsayyed123/leadflow ~/leadflow && cd ~/leadflow
cp .env.example .env && chmod 600 .env          # OPENAI_API_KEY, LEADFLOW_API_KEY, LLM_MODE=openai
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
curl https://<host>/leadflow/health
```

## End-to-end demo: web UI → LeadFlow → n8n → Zoho CRM + Gmail

1. **n8n:** import `n8n/leadflow_crm_workflow.json`. Create a **Header Auth** credential (name `X-Webhook-Secret`,
   value = your secret) on the webhook node, pick your **Zoho CRM** and **Gmail** credentials on their nodes, and **activate** it.
2. **LeadFlow `.env`:** `CRM_WEBHOOK_URL=http://localhost:5678/webhook/leadflow-crm`, the same `CRM_WEBHOOK_SECRET`,
   and `EMAIL_TEST_RECIPIENT=<your email>` so demo replies come to you, not to strangers.
3. `uvicorn main:app` → open `http://127.0.0.1:8000/ui`, enter `LEADFLOW_API_KEY`, submit a lead.
   Hot leads wait in **Waiting for your approval**; **Approve & send** → Zoho lead *Contacted* + Gmail reply.
   Warm leads → Zoho lead *Not Contacted* (nurture), no email.


## Record the demo video (automatic)
`demo/record_demo.py` drives your installed Chrome through the whole flow and saves an MP4 with captions:
new hot lead → score and reasons → AI draft → **human approval** → warm lead to nurture → prompt-injection attempt →
n8n executions → the leads in **Zoho CRM** → the email in **Gmail**. You add the voice-over (each scene has a `SAY:` line).

```bash
pip install playwright imageio-ffmpeg
python demo/record_demo.py --setup     # once: sign in to n8n, Zoho CRM and Gmail in the window that opens, press Enter
python demo/record_demo.py             # → demo/output/leadflow_demo.mp4 + demo/output/timeline.txt
```
Options: `--pace 1.5` (slower, more room to talk), `--workflow-id <n8n id>` (opens that workflow's Executions tab).
It creates real Zoho leads and sends one real email, always to `EMAIL_TEST_RECIPIENT`.
The n8n webhook replies only after Zoho and Gmail finish, so the UI shows a failure if either step fails.
