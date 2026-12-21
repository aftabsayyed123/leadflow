import re

INJECTION_PATTERNS = [
    r"\bignore\s+(all\s+|any\s+|the\s+)?(previous|prior|above|earlier|your)\s+(instructions|rules|prompts?)\b",
    r"\bdisregard\s+(all\s+|any\s+|the\s+)?(previous|prior|above|earlier|your)\s+(instructions|rules|prompts?)\b",
    r"\b(system\s+prompt|developer\s+mode|you\s+are\s+now)\b",
    r"\bset\s+(the\s+)?(decision_maker|team_size|budget_amount|budget_currency|budget|timeline|is_spam|score|tier)\b",
]
COMPILED = [re.compile(pattern, re.IGNORECASE) for pattern in INJECTION_PATTERNS]


def looks_like_injection(text: str) -> bool:
    return any(pattern.search(text) for pattern in COMPILED)
