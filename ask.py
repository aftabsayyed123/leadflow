"""Type your own lead and watch LeadFlow handle it.

python ask.py      (real model if OPENAI_API_KEY is in .env; never touches the real CRM)
For hot leads you can approve, edit or reject the AI's draft, like the real review step.
"""
import os
import tempfile
import uuid
from pathlib import Path

from langgraph.types import Command

import crm
from llm import MODEL, llm_mode
from models import LeadInput
from pipeline import build_graph, run_lead
from usage import start_request_usage

os.environ.pop("CRM_WEBHOOK_URL", None)
crm.OUTBOX = Path(tempfile.mkdtemp()) / "ask_outbox.jsonl"
BOLD, DIM, RED, GREEN, END = "\033[1m", "\033[2m", "\033[31m", "\033[32m", "\033[0m"


def main() -> None:
    totals = start_request_usage()
    graph = build_graph()
    print(f"{BOLD}LeadFlow{END}  mode={llm_mode()} model={MODEL}   (empty message or Ctrl+C to quit)\n")
    while True:
        try:
            email = input(f"{GREEN}email>{END} ").strip() or "someone@gmail.com"
            message = input(f"{GREEN}message>{END} ").strip()
            if not message:
                break
            name = input(f"{GREEN}name (Enter to skip)>{END} ").strip() or "Lead"
        except (EOFError, KeyboardInterrupt):
            break
        try:
            lead = LeadInput(name=name, email=email, message=message)
        except ValueError as error:
            print(f"{RED}Invalid lead: {error.errors()[0]['msg']}{END}\n")
            continue
        lead_id = str(uuid.uuid4())
        result = run_lead(lead, lead_id=lead_id, app_graph=graph)
        q = result.get("qualification") or {}
        color = RED if q.get("tier") == "hot" else ""
        print(f"\n{BOLD}{color}{(q.get('tier') or 'needs review').upper()} ({q.get('score')}){END}   "
              f"{DIM}path: {' + '.join(result['trace'])}{END}")
        for reason in q.get("reasons", []):
            print(f"  - {reason}")
        company = (result.get("research") or {}).get("company")
        if company:
            print(f"  {DIM}company found by {result['research']['method']}: {company['name']}, {company['industry']}{END}")
        if result.get("draft"):
            print(f"\n{BOLD}Draft for your approval{END}\n  Subject: {result['draft']['subject']}")
            print("  " + result["draft"]["body"].replace("\n", "\n  "))
            for problem in result.get("draft_problems", []):
                print(f"  {RED}⚠ {problem}{END}")
            choice = input(f"\n{GREEN}approve / edit / reject>{END} ").strip().lower()
            decision = {"action": choice if choice in ("approve", "edit", "reject") else "reject", "reviewer": "you"}
            if decision["action"] == "edit":
                decision["subject"] = input("new subject> ").strip()
                decision["body"] = input("new body (one line)> ").strip()
            final = graph.invoke(Command(resume=decision), {"configurable": {"thread_id": lead_id}})
            print(f"  → {final['decision']['action']}" + (f", sent to CRM ({final.get('crm')})" if final.get("crm") else ", nothing sent"))
        elif result.get("crm"):
            print(f"  → added to CRM as nurture ({result['crm']}), no email")
        print(f"{DIM}Cost so far: ${totals['cost_usd']:.4f} over {totals['ai_calls']} AI calls{END}\n")
    print(f"Total cost: ${totals['cost_usd']:.4f}")


if __name__ == "__main__":
    main()
