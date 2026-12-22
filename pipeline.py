import operator
import os
import uuid
from typing import Annotated, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from crm import send_to_crm

from extractor import extract_facts
from guardrails import looks_like_injection
from models import LeadFacts, LeadInput, Qualification
from researcher import Research, research_company
from scoring import qualify
from writer import Draft, check_draft, draft_reply


class LeadState(TypedDict, total=False):
    lead: dict
    facts: dict | None
    research: dict
    qualification: dict | None
    needs_review: bool
    flagged: bool
    lead_id: str
    draft: dict | None
    draft_problems: list[str]
    decision: dict
    crm: str
    trace: Annotated[list[str], operator.add]


def merge_facts(facts: LeadFacts, research: Research) -> LeadFacts:
    company = research.company
    if company is None:
        return facts
    updates = {}
    if facts.team_size is None:
        updates["team_size"] = company.employees
    updates["company"] = company.name      # a database match is more reliable than text extraction
    return facts.model_copy(update=updates)


def guard_node(state: LeadState) -> dict:
    flagged = looks_like_injection(state["lead"]["message"])
    return {"flagged": flagged, "trace": ["guard"]}


def flag_node(state: LeadState) -> dict:
    result = Qualification(score=0, tier="cold",
                           reasons=["Message tries to give the system instructions; sent to human review"])
    return {"qualification": result.model_dump(), "research": {"company": None, "method": "none", "note": "Skipped"},
            "needs_review": True, "trace": ["flag"]}


def after_guard(state: LeadState) -> list[str] | str:
    if state["flagged"]:
        return "flag"
    return ["extract", "research"]


def extract_node(state: LeadState) -> dict:
    facts = extract_facts(LeadInput.model_validate(state["lead"]))
    return {"facts": facts.model_dump() if facts else None, "trace": ["extract"]}


def research_node(state: LeadState) -> dict:
    research = research_company(LeadInput.model_validate(state["lead"]))
    return {"research": research.model_dump(), "trace": ["research"]}


def score_node(state: LeadState) -> dict:
    if state.get("facts") is None:
        return {"qualification": None, "needs_review": True, "trace": ["score"]}

    lead = LeadInput.model_validate(state["lead"])
    research = Research.model_validate(state["research"])
    facts = merge_facts(LeadFacts.model_validate(state["facts"]), research)
    result = qualify(lead, facts)
    if research.company:
        company = research.company
        result.reasons.append(
            f"Company: {company.name}, {company.industry}, {company.employees} people (found by {research.method})"
        )
    return {
        "facts": facts.model_dump(),
        "qualification": result.model_dump(),
        "needs_review": False,
        "trace": ["score"],
    }


def after_score(state: LeadState) -> str:
    qualification = state.get("qualification")
    if state.get("needs_review") or qualification is None:
        return END
    return {"hot": "write", "warm": "nurture"}.get(qualification["tier"], END)


def write_node(state: LeadState) -> dict:
    """Paid AI work happens here, BEFORE the node that pauses (a resumed node re-runs from its top)."""
    lead = LeadInput.model_validate(state["lead"])
    draft = draft_reply(lead, LeadFacts.model_validate(state["facts"]))
    if draft is None:
        return {"draft": None, "draft_problems": ["The AI draft was unusable; write the reply by hand"], "trace": ["write"]}
    return {"draft": draft.model_dump(), "draft_problems": check_draft(draft), "trace": ["write"]}


def clean_decision(raw) -> dict:
    """Human input is validated like AI input. Anything unclear becomes a reject: nothing is sent."""
    if not isinstance(raw, dict) or raw.get("action") not in ("approve", "edit", "reject"):
        return {"action": "reject", "note": "Invalid decision; treated as reject"}
    if raw["action"] == "edit":
        try:
            draft = Draft(subject=raw.get("subject", ""), body=raw.get("body", ""))
        except ValueError:
            return {"action": "reject", "note": "Edited email was invalid; treated as reject"}
        return {"action": "edit", "draft": draft.model_dump(), "reviewer": str(raw.get("reviewer", ""))[:80]}
    return {"action": raw["action"], "reviewer": str(raw.get("reviewer", ""))[:80]}


def approval_node(state: LeadState) -> dict:
    if state.get("draft") is None:                 # nothing safe to approve
        decision = interrupt({"lead_id": state.get("lead_id"), "draft": None, "problems": state.get("draft_problems", [])})
        decision = clean_decision(decision)
        if decision["action"] == "approve":
            decision = {"action": "reject", "note": "No draft to approve"}
        return {"decision": decision, "trace": ["approval"]}
    decision = interrupt({
        "lead_id": state.get("lead_id"),
        "draft": state["draft"],
        "problems": state.get("draft_problems", []),
        "qualification": state["qualification"],
    })
    return {"decision": clean_decision(decision), "trace": ["approval"]}


def after_approval(state: LeadState) -> str:
    return "crm" if state["decision"]["action"] in ("approve", "edit") else END


def crm_node(state: LeadState) -> dict:
    decision = state["decision"]
    email = decision.get("draft") or state["draft"]
    lead = state["lead"]
    result = send_to_crm({
        "lead_id": state.get("lead_id"),
        "stage": "contacted",
        "name": lead["name"],
        "email": lead["email"],
        "company": (state.get("facts") or {}).get("company"),
        "score": state["qualification"]["score"],
        "tier": state["qualification"]["tier"],
        "reasons": state["qualification"]["reasons"],
        "reply": email,
        "send_to": os.getenv("EMAIL_TEST_RECIPIENT") or lead["email"],     # demos: send to yourself, not the lead
        "approved_by": decision.get("reviewer", ""),
    })
    return {"crm": result, "trace": ["crm"]}


def nurture_node(state: LeadState) -> dict:
    lead = state["lead"]
    result = send_to_crm({
        "lead_id": state.get("lead_id"),
        "stage": "nurture",
        "name": lead["name"],
        "email": lead["email"],
        "company": (state.get("facts") or {}).get("company"),
        "score": state["qualification"]["score"],
        "tier": "warm",
        "reasons": state["qualification"]["reasons"],
    })
    return {"crm": result, "trace": ["nurture"]}


def build_graph(checkpointer=None):
    builder = StateGraph(LeadState)
    builder.add_node("guard", guard_node)
    builder.add_node("flag", flag_node)
    builder.add_node("extract", extract_node)
    builder.add_node("research", research_node)
    builder.add_node("score", score_node)
    builder.add_node("write", write_node)
    builder.add_node("approval", approval_node)
    builder.add_node("crm", crm_node)
    builder.add_node("nurture", nurture_node)

    builder.add_edge(START, "guard")
    builder.add_conditional_edges("guard", after_guard, ["flag", "extract", "research"])
    builder.add_edge("flag", END)
    builder.add_edge(["extract", "research"], "score")
    builder.add_conditional_edges("score", after_score, ["write", "nurture", END])
    builder.add_edge("write", "approval")
    builder.add_conditional_edges("approval", after_approval, ["crm", END])
    builder.add_edge("crm", END)
    builder.add_edge("nurture", END)
    return builder.compile(checkpointer=checkpointer or InMemorySaver())


graph = build_graph()


def run_lead(lead: LeadInput, lead_id: str | None = None, app_graph=None) -> LeadState:
    """Runs a lead until it finishes or pauses for approval (hot leads)."""
    lead_id = lead_id or str(uuid.uuid4())
    config = {"configurable": {"thread_id": lead_id}}
    return (app_graph or graph).invoke({"lead": lead.model_dump(), "lead_id": lead_id, "trace": []}, config)
