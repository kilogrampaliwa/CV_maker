"""
Universal CV generator — Stage 1.

Creates a broad, high-quality CV from the user profile data.
Per stage_idea.md: order experience/skills/education, highlight achievements.
"""

import json
import logging
from pathlib import Path

from hitl import HITLManager
from llm import LLMClient
from user_data import ProfileLoader

logger = logging.getLogger("main")


class UniversalCVGenerator:
    def __init__(self, llm: LLMClient, hitl: HITLManager, profile_loader: ProfileLoader):
        self.llm = llm
        self.hitl = hitl
        self.profile_loader = profile_loader

    def generate(self) -> dict:
        """
        Generate a Universal CV JSON from user profile.
        Uses to_cv_writer_prompt() which includes ALL source material:
        enriched profile + projects from old CV + original descriptions.
        HITL confirms before returning.
        """
        profile_text = self.profile_loader.to_cv_writer_prompt()

        logger.info("[UniversalCV] Generating Universal CV...")
        print("\n[CV] Generating Universal CV from your profile data...")

        try:
            raw, model = self.llm.complete_with_prompt(
                "universal_cv.md",
                user_content=(
                    "Write the Universal CV now. Return ONLY the JSON object."
                ),
                variables={"CANDIDATE_PROFILE": profile_text},
                task="universal_cv",
                max_tokens=4096,
                temperature=0.5,
            )
        except FileNotFoundError:
            messages = [
                {"role": "system", "content": _UNIVERSAL_INLINE_PROMPT + "\n\n" + profile_text},
                {"role": "user", "content": "Create the Universal CV JSON now."},
            ]
            raw, model = self.llm.complete(messages, temperature=0.4, max_tokens=3000)

        cv_data = self._parse_cv_json(raw, model)
        logger.info("[UniversalCV] Generated with model=%s", model)

        if not self.hitl.review_item(
            "Universal CV preview",
            {k: str(v)[:120] for k, v in cv_data.items()},
            action_label="Accept and save",
        ):
            raise RuntimeError("Universal CV rejected by user.")

        return cv_data

    @staticmethod
    def _parse_cv_json(raw: str, model: str) -> dict:
        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            text = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            logger.error("[UniversalCV] JSON parse failed (model=%s). Raw: %s", model, raw[:400])
            # Return minimal stub so pipeline can continue
            return {"error": "parse_failed", "raw": raw}


_UNIVERSAL_INLINE_PROMPT = (
    "You are a professional CV writer for IT/engineering roles. "
    "Create a Universal CV JSON object. Fields: name, tagline, summary, experience, "
    "education, skills, languages, certifications, projects, personal_strengths. "
    "Base everything ONLY on the candidate profile provided. No hallucination. "
    "Return ONLY valid JSON."
)
