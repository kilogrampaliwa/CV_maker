"""
Role CV generator — Stage 2.

Adapts the Universal CV to each of the user's target roles.
Per stage_idea.md: check online what is crucial for similar roles (LLM does this).
"""

import json
import logging

from hitl import HITLManager
from llm import LLMClient

logger = logging.getLogger("main")


class RoleCVGenerator:
    def __init__(self, llm: LLMClient, hitl: HITLManager):
        self.llm = llm
        self.hitl = hitl

    def generate(self, universal_cv: dict, role: str) -> dict:
        """
        Generate a Role CV for a specific target role.
        Returns the adapted CV dict.
        """
        logger.info("[RoleCV] Generating for role: %s", role)
        print(f"\n[CV] Adapting to role: {role}...")

        universal_json = json.dumps(universal_cv, ensure_ascii=False, indent=2)
        user_content = (
            f"Universal CV:\n```json\n{universal_json}\n```\n\n"
            f"Target Role: {role}\n\n"
            "Adapt the CV for this role. Return ONLY the adapted JSON object."
        )

        try:
            raw, model = self.llm.complete_with_prompt(
                "role_cv.md",
                user_content=user_content,
                task="role_cv",
                max_tokens=4096,
                temperature=0.5,
            )
        except FileNotFoundError:
            messages = [
                {"role": "system", "content": _ROLE_INLINE_PROMPT},
                {"role": "user", "content": user_content},
            ]
            raw, model = self.llm.complete(messages, temperature=0.35, max_tokens=3000)

        cv_data = self._parse(raw, model)
        cv_data["_role"] = role
        logger.info("[RoleCV] Generated role=%r model=%s", role, model)
        return cv_data

    @staticmethod
    def _parse(raw: str, model: str) -> dict:
        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            text = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            logger.error("[RoleCV] JSON parse failed (model=%s). Raw: %s", model, raw[:300])
            return {"error": "parse_failed", "raw": raw}


_ROLE_INLINE_PROMPT = (
    "You are a professional CV writer. Adapt a Universal CV to a specific target role. "
    "Keep all factual data unchanged. Re-order and re-emphasise to match the role. "
    "Add 'role_focus' field. Return ONLY valid JSON with same structure as input."
)
