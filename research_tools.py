import json
from pathlib import Path

COMPANIES_FILE = Path("data/companies.json")
MAX_RESULTS = 3
MIN_SEARCH_LENGTH = 3


def load_companies() -> list[dict]:
    return json.loads(COMPANIES_FILE.read_text(encoding="utf-8"))


def lookup_company_by_domain(domain: str) -> dict | None:
    domain = domain.strip().lower()
    return next((company for company in load_companies() if company["domain"] == domain), None)


def get_company(company_id: str) -> dict | None:
    return next((company for company in load_companies() if company["id"] == company_id), None)


def search_companies(name: str) -> list[dict]:
    words = name.strip().lower()
    if len(words) < MIN_SEARCH_LENGTH:
        return []
    matches = [company for company in load_companies() if words in company["name"].lower()]
    return [
        {"id": c["id"], "name": c["name"], "industry": c["industry"], "country": c["country"]}
        for c in matches[:MAX_RESULTS]
    ]


TOOLS = [{
    "type": "function",
    "function": {
        "name": "search_companies",
        "description": "Search the company database by company name. Returns up to 3 matches with their ids.",
        "parameters": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "A company name, or part of one"}},
            "required": ["name"],
        },
    },
}]
