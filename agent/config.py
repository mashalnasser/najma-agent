"""All settings in one place. Everything can be overridden from .env or the environment."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _f(name: str, default: str) -> str:
    return os.getenv(name, default).strip()


# --- Model -------------------------------------------------------------------
MODEL = _f("MODEL", "claude-opus-5-5")
# low = fastest. Speed is 12 of 70 automated points and replies over 60s score 0.
EFFORT = _f("EFFORT", "low")
MAX_TOKENS = int(_f("MAX_TOKENS", "4000"))
# Server-side refusal fallback (beta). Set to "0" if your key rejects the beta.
USE_FALLBACKS = _f("USE_FALLBACKS", "1") == "1"

# --- Time budget (the grader cuts replies at 60s) ------------------------------
DEADLINE_SECONDS = float(_f("DEADLINE_SECONDS", "45"))
MAX_STEPS = int(_f("MAX_STEPS", "10"))

# --- Server ------------------------------------------------------------------
HOST = _f("HOST", "0.0.0.0")
PORT = int(_f("PORT", "9000"))

# --- Bank tools --------------------------------------------------------------
# The bank tools are described in BANK_TOOLS_FILE (name, HTTP path, schema).
# Before the day it points at the fake bank in mock_bank/ (port 8001).
# On the day: rewrite config/bank_tools.json from the manual / starter agent.
BANK_BASE_URL = _f("BANK_BASE_URL", "http://localhost:8001")
BANK_API_KEY = _f("BANK_API_KEY", "")
BANK_TOOLS_FILE = Path(_f("BANK_TOOLS_FILE", str(ROOT / "config" / "bank_tools.json")))
BANK_TIMEOUT = float(_f("BANK_TIMEOUT", "10"))

# --- Policies ----------------------------------------------------------------
POLICY_DIR = Path(_f("POLICY_DIR", str(ROOT / "policies")))
# If the whole policy pack is shorter than this, it goes straight into the
# (cached) system prompt. Longer packs are only reachable through search_policy.
POLICY_INLINE_MAX_CHARS = int(_f("POLICY_INLINE_MAX_CHARS", "200000"))

# --- Logs --------------------------------------------------------------------
DB_PATH = Path(_f("DB_PATH", str(ROOT / "data" / "runs.db")))
