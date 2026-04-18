"""Central configuration for CV Maker."""

import json
import os
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────────────
ROOT_DIR      = Path(__file__).parent
AI_DIR        = ROOT_DIR / "ai"
USER_DATA_DIR = ROOT_DIR / "user_data_folders"
CVS_DIR       = ROOT_DIR / "cvs_created"
LOGS_DIR      = ROOT_DIR / "logs"
DB_PATH       = ROOT_DIR / "cv_maker.db"
TEMPLATES_DIR = ROOT_DIR / "cv_generator" / "templates"
PROMPTS_DIR   = ROOT_DIR / "llm" / "prompts"

# Create dirs that must exist at startup
for _d in [LOGS_DIR, CVS_DIR]:
    _d.mkdir(parents=True, exist_ok=True)

# ── API Keys ───────────────────────────────────────────────────────────────────
_keys_path = ROOT_DIR / "api_keys" / "keys.json"
try:
    with open(_keys_path) as _f:
        _keys = json.load(_f)
    OPENROUTER_API_KEY: str = _keys["OPEN_ROUTER"]["key"]
except (FileNotFoundError, KeyError):
    OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1/chat/completions"

# ── LLM Cascade ────────────────────────────────────────────────────────────────
# Ordered cheapest → most expensive
# CV writing tasks start at claude-haiku (index 1) and escalate from there.
LLM_CASCADE = [
    "google/gemini-2.0-flash-001",
    "anthropic/claude-haiku-4-5",
    "anthropic/claude-sonnet-4-5",
    "anthropic/claude-opus-4-5",
]

# ── CV Categories ──────────────────────────────────────────────────────────────
# Defined here for reference; the canonical list lives in generate_cvs.py.
CV_CATEGORY_IDS = [
    "python_automation",
    "data_engineering",
    "ai_llm",
    "backend",
]

# ── Offer filter threshold ──────────────────────────────────────────────────────
FILTER_THRESHOLD = 0.30

# ── Logging ────────────────────────────────────────────────────────────────────
LOG_MAIN = LOGS_DIR / "main.log"
LOG_LLM  = LOGS_DIR / "llm.log"
LOG_DB   = LOGS_DIR / "database.log"
