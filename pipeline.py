import operator
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from extractor import extract_facts
from guardrails import looks_like_injection
from models import LeadFacts, LeadInput, Qualification
from researcher import Research, research_company
from scoring import qualify


class LeadState(TypedDict, total=False):
    lead: dict
    facts: dict | None
    research: dict
    qualification: dict | None
    needs_review: bool
    flagged: bool
    trace: Annotated[list[str], operator.add]


def merge_facts(facts: LeadFacts, research: Research) -> LeadFacts:
    company = research.company
    if company is None:
        return facts
    updates = {}
    if facts.team_size is None:
        updates["team_size"] = company.employees
    if facts.company is None:
        updates["company"] = company.name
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


def build_graph():
    builder = StateGraph(LeadState)
    builder.add_node("guard", guard_node)
    builder.add_node("flag", flag_node)
    builder.add_node("extract", extract_node)
    builder.add_node("research", research_node)
    builder.add_node("score", score_node)

    builder.add_edge(START, "guard")
    builder.add_conditional_edges("guard", after_guard, ["flag", "extract", "research"])
    builder.add_edge("flag", END)
    builder.add_edge(["extract", "research"], "score")
    builder.add_edge("score", END)
    return builder.compile()


graph = build_graph()


def run_lead(lead: LeadInput) -> LeadState:
    return graph.invoke({"lead": lead.model_dump(), "trace": []})
