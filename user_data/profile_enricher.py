"""
Profile Enricher — uses LLM to synthesise all raw user data into a rich, structured profile.

Combines:
  - All user .md files (skills, roles, personal)
  - Structured CV extraction result (work_experience_structured.json / education_structured.json)
  - Old LaTeX CV text

Outputs:
  - user_data_folders/enriched_profile.json — full structured profile used by CV generators

This replaces the need for ProfileLoader to rely on sparse .md placeholders.
After running this once, all future CV generation uses the enriched profile.

Per using_llm_rules.md: HITL before writing. Uses claude-haiku as default task model.
"""

import json
import logging
from pathlib import Path

from config import USER_DATA_DIR, PROMPTS_DIR
from hitl import HITLManager
from llm import LLMClient
from .profile_loader import ProfileLoader

logger = logging.getLogger("main")

_ENRICHED_OUTPUT = USER_DATA_DIR / "enriched_profile.json"
_WE_STRUCTURED = USER_DATA_DIR / "work_experience" / "input" / "work_experience_structured.json"
_EDU_STRUCTURED = USER_DATA_DIR / "education" / "input" / "education_structured.json"


class ProfileEnricher:
    """Synthesises all raw profile data into one rich JSON using LLM."""

    def __init__(self, llm: LLMClient, hitl: HITLManager, profile_loader: ProfileLoader):
        self.llm = llm
        self.hitl = hitl
        self.loader = profile_loader

    # ── Public ────────────────────────────────────────────────────────��───────

    def run(self, force: bool = False) -> dict:
        """
        Build enriched profile. If enriched_profile.json already exists, skip unless force=True.
        Returns the enriched profile dict.
        """
        if _ENRICHED_OUTPUT.exists() and not force:
            print(f"[ProfileEnricher] Enriched profile already exists at {_ENRICHED_OUTPUT}")
            print("  Use --force to regenerate.")
            return json.loads(_ENRICHED_OUTPUT.read_text(encoding="utf-8"))

        print("\n[ProfileEnricher] Enriching profile with LLM...")
        logger.info("[ProfileEnricher] Starting profile enrichment.")

        # Build input context
        raw_profile = self.loader.to_prompt_text()
        structured_we = self._load_json(_WE_STRUCTURED)
        structured_edu = self._load_json(_EDU_STRUCTURED)

        user_content = self._build_user_content(raw_profile, structured_we, structured_edu)

        # Load prompt
        prompt_path = PROMPTS_DIR / "profile_enricher.md"
        if prompt_path.exists():
            system_prompt = prompt_path.read_text(encoding="utf-8")
        else:
            system_prompt = (
                "You are a career advisor. Combine raw notes and CV data into a rich structured "
                "profile JSON. Return ONLY valid JSON."
            )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

        try:
            raw, model = self.llm.complete_for_task(
                "profile_enrich", messages, temperature=0.3, max_tokens=4096
            )
            logger.info("[ProfileEnricher] LLM done. model=%s", model)
        except Exception as exc:
            logger.error("[ProfileEnricher] LLM failed: %s", exc)
            print(f"[ProfileEnricher] LLM error: {exc}")
            return {}

        enriched = self._parse_json(raw, model)
        if not enriched:
            return {}

        # Preview
        print("\n[ProfileEnricher] Enrichment preview:")
        print(f"  Summary: {(enriched.get('professional_summary') or '')[:120]}...")
        print(f"  Work entries: {len(enriched.get('work_experience', []))}")
        print(f"  Key strengths: {enriched.get('key_strengths', [])}")

        if not self.hitl.confirm("Save enriched profile?", default=True):
            print("[ProfileEnricher] Cancelled.")
            return enriched

        _ENRICHED_OUTPUT.write_text(
            json.dumps(enriched, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.info("[ProfileEnricher] Saved enriched profile to %s", _ENRICHED_OUTPUT)
        print(f"[ProfileEnricher] Saved → {_ENRICHED_OUTPUT}")
        return enriched

    def load_enriched(self) -> dict | None:
        """Load already-saved enriched profile, or None if not yet generated."""
        if _ENRICHED_OUTPUT.exists():
            return json.loads(_ENRICHED_OUTPUT.read_text(encoding="utf-8"))
        return None

    # ── Helpers ────────────────���──────────────────────────────────────────────

    @staticmethod
    def _build_user_content(raw_profile: str, we: list, edu: list) -> str:
        parts = ["## Raw Profile Notes (from .md files)\n", raw_profile]
        if we:
            parts.append("\n## Structured Work Experience (extracted from old CV)\n")
            parts.append(json.dumps(we, ensure_ascii=False, indent=2))
        if edu:
            parts.append("\n## Structured Education (extracted from old CV)\n")
            parts.append(json.dumps(edu, ensure_ascii=False, indent=2))
        parts.append(
            "\n\nCombine all the above into a single rich enriched profile JSON as instructed."
        )
        return "\n".join(parts)

    @staticmethod
    def _load_json(path: Path) -> list:
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass
        return []

    @staticmethod
    def _parse_json(raw: str, model: str) -> dict:
        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            text = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
        try:
            data = json.loads(text)
            assert isinstance(data, dict)
            return data
        except (json.JSONDecodeError, AssertionError) as exc:
            logger.error("[ProfileEnricher] JSON parse failed (model=%s): %s. Raw: %s",
                         model, exc, raw[:400])
            return {}
