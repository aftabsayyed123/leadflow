"""Live check against the real model: tiers, research, AI drafts for hot leads, and total cost.

python live_check.py            (needs OPENAI_API_KEY in .env; never touches the real CRM)
"""
import json
import os
import tempfile
from pathlib import Path

from langgraph.types import Command

import crm
from llm import MODEL, llm_mode
from models import LeadInput
from pipeline import build_graph, run_lead
from usage import start_request_usage

os.environ.pop("CRM_WEBHOOK_URL", None)
crm.OUTBOX = Path(tempfile.mkdtemp()) / "live_outbox.jsonl"      # throwaway: no real CRM writes

CASES = json.loads(Path("sample_leads.json").read_text(encoding="utf-8"))


def main() -> None:
    print(f"Mode: {llm_mode()}  Model: {MODEL}\n")
    if llm_mode() != "openai":
        print("WARNING: no OPENAI_API_KEY found, so this is the offline fake model, not a live test.\n")
    totals = start_request_usage()
    graph = build_graph()
    passed, approved_one = 0, False

    for number, case in enumerate(CASES, start=1):
        lead = LeadInput.model_validate(case["lead"])
        result = run_lead(lead, lead_id=f"live-{number}", app_graph=graph)
        q = result.get("qualification") or {}
        ok = q.get("tier") == case["expected_tier"]
        passed += ok
        company = (result.get("research") or {}).get("company")
        print(f"#{number} {lead.name}: {'PASS' if ok else 'FAIL'} {q.get('tier')} ({q.get('score')}), expected {case['expected_tier']}"
              f"  | company: {company['name'] if company else 'none'} [{result['research']['method']}]"
              f"  | path: {' + '.join(result['trace'])}")
        if not ok:
            for reason in q.get("reasons", []):
                print(f"     - {reason}")

        if result.get("draft"):
            print(f"     DRAFT subject: {result['draft']['subject']}")
            for line in result["draft"]["body"].splitlines():
                print(f"       | {line}")
            print(f"     Code checks: {result['draft_problems'] or 'no problems'}")
            if not approved_one:
                final = graph.invoke(Command(resume={"action": "approve", "reviewer": "live-check"}),
                                     {"configurable": {"thread_id": f"live-{number}"}})
                print(f"     Approved → CRM: {final.get('crm')}  path: {' + '.join(final['trace'])}")
                approved_one = True
        print()

    print(f"Score: {passed}/{len(CASES)}")
    print(f"AI calls: {totals['ai_calls']}  tokens in/out: {totals['input_tokens']}/{totals['output_tokens']}"
          f"  cost: ${totals['cost_usd']:.4f}")


if __name__ == "__main__":
    main()
