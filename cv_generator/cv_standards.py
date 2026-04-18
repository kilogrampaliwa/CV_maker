"""
CV Standards Checker — virtual "online check" via LLM.

The LLM uses its knowledge of the 2025 European IT hiring market to produce
structured guidelines for each job category. These guidelines are fed back
into the CV generation step so the output is market-aware, not generic.

This is a one-call operation: ask the LLM, parse the JSON, return it.
The result is NOT stored — it is consumed immediately during generation.
"""

import json
import logging

from llm import LLMClient

logger = logging.getLogger("cv_standards")


def check_cv_online_standards(llm: LLMClient, category: dict) -> dict:
    """
    Ask the LLM what makes a strong CV for the given job category in 2025.

    The LLM acts as a senior technical recruiter and returns structured
    insights about what hiring managers look for, what to emphasise,
    and what common mistakes to avoid.

    Args:
        llm:       LLMClient instance
        category:  {"id", "name", "description"}

    Returns:
        dict with keys:
          key_requirements        — must-have signals for this role
          buzzwords_to_include    — tech terms that resonate with recruiters
          section_priorities      — what to lead with vs. de-emphasise
          red_flags               — things that cause instant rejections
          differentiators         — what makes a candidate stand out
          tone_and_style          — tone guidance for the writing
          summary_conclusion      — 3-4 sentence conclusion for the CV generator
    """
    logger.info("[CVStandards] Checking standards for: %s", category["name"])

    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Job Category: {category['name']}\n"
                f"Description: {category['description']}\n\n"
                "Return the CV quality standards JSON for this category now."
            ),
        },
    ]

    try:
        raw, model = llm.complete(messages, temperature=0.2, max_tokens=1800)
        result = _parse_json(raw, category["id"])
        logger.info("[CVStandards] Done — %s model=%s", category["name"], model)
        return result
    except Exception as exc:
        logger.warning("[CVStandards] Failed for %s: %s — returning empty", category["name"], exc)
        return {}


def _parse_json(raw: str, context: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        text = (
            "\n".join(lines[1:-1])
            if lines[-1].strip() == "```"
            else "\n".join(lines[1:])
        )
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        logger.warning("[CVStandards] JSON parse failed for %s — returning empty", context)
        return {}


# ── System Prompt ──────────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """\
You are a senior technical recruiter with 10+ years of experience hiring for \
Python, data, AI/ML, and backend roles in the European IT market \
(primarily Poland, Germany, Netherlands, UK) as of 2025.

Your task: for the given job category, produce structured guidance on what \
makes a STRONG candidate CV. Base this on real hiring patterns you know from \
reviewing thousands of CVs and conducting hundreds of technical interviews.

This output will be used by an AI CV writer to adapt a candidate's Universal CV \
for the specific category. Make it actionable and specific — not generic platitudes.

Return ONLY a valid JSON object with this exact structure:
{
  "key_requirements": [
    "5–8 concrete signals that MUST appear in a strong CV for this role"
  ],
  "buzzwords_to_include": [
    "Tech terms, frameworks, patterns that instantly signal competence to recruiters"
  ],
  "section_priorities": {
    "lead_with": ["sections or types of content to put first / emphasise most"],
    "de_emphasise": ["sections to keep short or put at the bottom"]
  },
  "red_flags": [
    "3–5 things that make a recruiter skip a CV for this specific role"
  ],
  "differentiators": [
    "3–5 things that make a candidate stand out vs. the typical applicant pile"
  ],
  "tone_and_style": "2–3 sentences: what tone and writing style works best for this category",
  "summary_conclusion": "3–4 sentence takeaway the AI CV writer should keep in mind while writing"
}

Be specific. This is for a real candidate — their background will be provided in the
Universal CV JSON that follows. Do not invent assumptions about their background.
"""
