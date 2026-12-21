import json
from pathlib import Path

from models import LeadInput
from pipeline import run_lead

CASES = json.loads(Path("sample_leads.json").read_text(encoding="utf-8"))


def main() -> None:
    passed = 0
    for number, case in enumerate(CASES, start=1):
        lead = LeadInput.model_validate(case["lead"])
        result = run_lead(lead)
        research = result["research"]
        company = research["company"]["name"] if research["company"] else "none"

        if result["qualification"] is None:
            print(f"#{number} {lead.name}: FAIL [needs human review: extraction failed]")
            continue

        qualification = result["qualification"]
        ok = qualification["tier"] == case["expected_tier"]
        passed += ok
        status = "PASS" if ok else "FAIL"
        review = "  [flagged for human review]" if result["needs_review"] else ""
        print(f"#{number} {lead.name}: {status} {qualification['tier']} ({qualification['score']}), expected {case['expected_tier']}{review}")
        print(f"     company: {company} [{research['method']}]  path: {' + '.join(result['trace'])}")
        for reason in qualification["reasons"]:
            print(f"     - {reason}")

    print(f"\nScore: {passed}/{len(CASES)}")


if __name__ == "__main__":
    main()
