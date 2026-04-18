"""
CategoryCVGenerator — writes Universal CV + per-category CVs via LLM.

Source of truth: RawProfileReader — reads ONLY the user's own hand-written
notes from user_data_folders/*/input/*.md. Nothing pre-generated (no
enriched_profile.json, no old CV text) is passed to the LLM, so the model
is forced to interpret the raw notes and write entirely new content.

Design rules:
- LLM reads raw notes and WRITES from them — no copy-paste
- All facts come from user_data_folders/*/input/*.md files
- HITL confirms the Universal CV before category CVs are generated
- No PII in any LLM call (added by renderer at last stage only)
"""

import json
import logging

from hitl import HITLManager
from llm import LLMClient
from user_data.raw_profile_reader import RawProfileReader

logger = logging.getLogger("category_cv")


class CategoryCVGenerator:
    """
    Generates:
      1. Universal CV — broad, market-ready, written fresh from raw notes
      2. Per-category CVs — adapted from the Universal CV for each target market
    """

    def __init__(self, llm: LLMClient, hitl: HITLManager, reader: RawProfileReader):
        self.llm = llm
        self.hitl = hitl
        self.reader = reader

    # ── Stage 1: Universal CV ──────────────────────────────────────────────────

    def generate_universal(self) -> dict:
        """
        Generate a Universal CV from the user's raw input notes.

        The LLM receives the unpolished notes exactly as the user wrote them
        and must interpret, judge, and write entirely new professional text.
        HITL confirms before category generation starts.
        """
        raw_profile = self.reader.to_prompt()
        logger.info("[CategoryCV] Generating Universal CV from raw notes")

        raw, model = self.llm.complete_with_prompt(
            "universal_cv.md",
            user_content="Write the Universal CV now. Return ONLY the JSON object.",
            variables={"CANDIDATE_PROFILE": raw_profile},
            task="universal_cv",
            max_tokens=4096,
            temperature=0.6,
        )

        cv_data = _parse_json(raw, model, "universal")
        logger.info("[CategoryCV] Universal CV done — model=%s", model)

        if not self.hitl.review_item(
            "Universal CV preview (from raw notes)",
            {k: str(v)[:160] for k, v in cv_data.items() if not k.startswith("_")},
            action_label="Accept — proceed to category CVs",
        ):
            raise RuntimeError("Universal CV rejected by user.")

        return cv_data

    # ── Stage 2: Category CV ───────────────────────────────────────────────────

    def generate_category(
        self,
        universal_cv: dict,
        category: dict,
        standards: dict | None = None,
    ) -> dict:
        """
        Generate a category-tailored CV from the Universal CV.

        Args:
            universal_cv:  Output of generate_universal()
            category:      {"id", "name", "description"} from CV_CATEGORIES
            standards:     Optional output from cv_standards.check_cv_online_standards()
        """
        logger.info("[CategoryCV] Generating category CV: %s", category["name"])

        universal_json = json.dumps(universal_cv, ensure_ascii=False, indent=2)

        standards_block = ""
        if standards:
            standards_block = (
                "\n\n## Current CV Standards for This Category\n"
                "The following was gathered by researching what hiring managers look for "
                "in this role category in 2025. Apply these insights when adapting:\n\n"
                + json.dumps(standards, ensure_ascii=False, indent=2)
            )

        user_content = (
            f"Universal CV (source — do not copy, rewrite):\n"
            f"```json\n{universal_json}\n```\n\n"
            f"Target Category: **{category['name']}**\n"
            f"Category Focus: {category['description']}"
            f"{standards_block}\n\n"
            "Adapt the CV for this category now. Return ONLY the adapted JSON object."
        )

        raw, model = self.llm.complete_with_prompt(
            "category_cv.md",
            user_content=user_content,
            task="role_cv",
            max_tokens=4096,
            temperature=0.5,
        )

        cv_data = _parse_json(raw, model, category["id"])
        cv_data["_category"] = category["name"]

        # Always overwrite sidebar + education with the full Universal CV data.
        # The LLM must never trim these — they render as fixed sections.
        for field in ("skills", "languages", "certifications", "personal_strengths", "education"):
            if field in universal_cv:
                cv_data[field] = universal_cv[field]

        logger.info("[CategoryCV] Done: %s — model=%s", category["name"], model)
        return cv_data


# ── Helpers ───────────────────────────────────────────────────────────────────

def _parse_json(raw: str, model: str, context: str) -> dict:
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
        logger.error(
            "[CategoryCV] JSON parse failed — context=%s model=%s raw=%s",
            context, model, raw[:400],
        )
        return {"error": "parse_failed", "raw": raw, "_context": context}
