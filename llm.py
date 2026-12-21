"""One place that decides how the project talks to a language model.

LLM_MODE=openai  -> real OpenAI calls (needs OPENAI_API_KEY)
LLM_MODE=fake    -> deterministic offline stand-ins in fake_llm.py (tests, CI, demos without a key)
If LLM_MODE is not set, the mode is "openai" when a key exists, otherwise "fake".
"""
import os
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()

MODEL = os.getenv("MODEL", "gpt-4o-mini")


def llm_mode() -> str:
    mode = os.getenv("LLM_MODE", "").strip().lower()
    if mode in ("openai", "fake"):
        return mode
    return "openai" if os.getenv("OPENAI_API_KEY") else "fake"


@lru_cache(maxsize=1)
def get_client():
    from openai import OpenAI          # imported here so fake mode never needs a key
    return OpenAI(timeout=30, max_retries=2)
