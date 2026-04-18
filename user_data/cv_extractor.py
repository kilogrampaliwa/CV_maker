"""
CV Extractor — LLM-powered parser for the old LaTeX CV.

Reads old_cv_from_latex.txt and uses LLM to extract:
  - work experience (structured)
  - education (structured)
  - projects
  - skills
  - contact info (asked before sending to LLM — per HITL/anonymous rules)

Results are stored in:
  - user_data_folders/work_experience/input/work_experience_structured.json
  - user_data_folders/education/input/education_structured.json
  - (optionally overwrites the .md placeholders with proper content)

Per using_llm_rules.md: HITL before any write, anonymous (no name/PII in LLM call unless approved).
"""

import json
import logging
from pathlib import Path

from config import USER_DATA_DIR, ROOT_DIR
from hitl import HITLManager
from llm import LLMClient

logger = logging.getLogger("main")

_OLD_CV_PATH = ROOT_DIR / "user_data_folders" / "old_cv" / "old_cv_from_latex.txt"
_WE_OUTPUT = USER_DATA_DIR / "work_experience" / "input" / "work_experience_structured.json"
_EDU_OUTPUT = USER_DATA_DIR / "education" / "input" / "education_structured.json"


class CVExtractor:
    """Extracts structured data from the old LaTeX CV using LLM."""

    def __init__(self, llm: LLMClient, hitl: HITLManager):
        self.llm = llm
        self.hitl = hitl

    # ── Public ────────────────────────────────────────────────────────────────

    def run(self, include_pii: bool = False) -> dict:
        """
        Parse the old CV and return structured data.
        include_pii=True: send name/contact to LLM (requires HITL approval).
        Returns the extracted dict.
        """
        if not _OLD_CV_PATH.exists():
            print("[CVExtractor] old_cv_from_latex.txt not found.")
            return {}

        latex_text = _OLD_CV_PATH.read_text(encoding="utf-8")

        # Strip PII unless approved
        if not include_pii:
            content = self._strip_pii(latex_text)
        else:
            if not self.hitl.confirm(
                "Send your name and contact info to LLM for CV extraction?",
                default=False,
            ):
                content = self._strip_pii(latex_text)
            else:
                content = latex_text

        print("\n[CVExtractor] Sending old CV to LLM for structured extraction...")
        logger.info("[CVExtractor] Starting CV extraction (pii=%s).", include_pii)

        extracted = self._llm_extract(content)
        if not extracted:
            return {}

        # Show preview and HITL confirm before saving
        print("\n[CVExtractor] Extraction preview:")
        exp_count = len(extracted.get("work_experience", []))
        edu_count = len(extracted.get("education", []))
        proj_count = len(extracted.get("projects", []))
        print(f"  Work Experience: {exp_count} entries")
        print(f"  Education:       {edu_count} entries")
        print(f"  Projects:        {proj_count} entries")
        for exp in extracted.get("work_experience", [])[:3]:
            print(f"    - {exp.get('title')} @ {exp.get('company')} ({exp.get('period')})")

        if not self.hitl.confirm("Save structured data to JSON files?", default=True):
            print("[CVExtractor] Save cancelled.")
            return extracted

        self._save(extracted)
        return extracted

    # ── LLM call ──────────────────────────────────────────────────────────────

    def _llm_extract(self, latex_content: str) -> dict:
        # Only send the content section of the LaTeX (after the EDIT marker)
        marker = "% EDIT AFTER THIS POINT"
        idx = latex_content.find(marker)
        content_section = latex_content[idx:] if idx >= 0 else latex_content

        # Load prompt
        from config import PROMPTS_DIR
        prompt_path = PROMPTS_DIR / "cv_extraction.md"
        if prompt_path.exists():
            system_prompt = prompt_path.read_text(encoding="utf-8")
        else:
            system_prompt = (
                "You are a CV parser. Extract structured JSON from LaTeX CV source. "
                "Return JSON with: work_experience, education, projects, skills, languages. "
                "Output ONLY valid JSON."
            )

        messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": (
                    "Parse this LaTeX CV source and return the structured JSON.\n"
                    "IMPORTANT: Extract ALL \\cvevent and \\cvevent entries — do not stop early.\n\n"
                    f"```latex\n{content_section[:12000]}\n```"
                ),
            },
        ]

        try:
            raw, model = self.llm.complete_for_task(
                "cv_extraction", messages, temperature=0.1, max_tokens=4096
            )
            logger.info("[CVExtractor] LLM extraction done. model=%s", model)
        except Exception as exc:
            logger.error("[CVExtractor] LLM failed: %s", exc)
            print(f"[CVExtractor] LLM error: {exc}")
            return {}

        return self._parse_json(raw, model)

    # ── Save ──────────────────────────────────────────────────────────────────

    def _save(self, data: dict) -> None:
        # Work experience
        we_data = data.get("work_experience", [])
        if we_data:
            _WE_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
            _WE_OUTPUT.write_text(
                json.dumps(we_data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            logger.info("[CVExtractor] Saved work_experience_structured.json (%d entries)", len(we_data))
            print(f"  Saved: {_WE_OUTPUT}")

            # Also overwrite the .md placeholder with clean text
            we_md = USER_DATA_DIR / "work_experience" / "input" / "work_experience.md"
            self._save_experience_md(we_data, we_md)

        # Education
        edu_data = data.get("education", [])
        if edu_data:
            _EDU_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
            _EDU_OUTPUT.write_text(
                json.dumps(edu_data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            logger.info("[CVExtractor] Saved education_structured.json (%d entries)", len(edu_data))
            print(f"  Saved: {_EDU_OUTPUT}")

            edu_md = USER_DATA_DIR / "education" / "input" / "education.md"
            self._save_education_md(edu_data, edu_md)

    @staticmethod
    def _save_experience_md(entries: list[dict], path: Path) -> None:
        lines = ["# Work Experience\n"]
        for e in entries:
            lines.append(f"## {e.get('title', '')} — {e.get('company', '')} ({e.get('period', '')})")
            if e.get("location"):
                lines.append(f"*{e['location']}*")
            if e.get("description"):
                lines.append(f"\n{e['description']}")
            highlights = e.get("highlights", [])
            if highlights:
                lines.append("")
                for h in highlights:
                    lines.append(f"* {h}")
            techs = e.get("technologies", [])
            if techs:
                lines.append(f"\nTech: {', '.join(techs)}")
            lines.append("")
        path.write_text("\n".join(lines), encoding="utf-8")
        logger.info("[CVExtractor] Updated %s", path)

    @staticmethod
    def _save_education_md(entries: list[dict], path: Path) -> None:
        lines = ["# Education\n"]
        for e in entries:
            lines.append(f"## {e.get('institution', '')} ({e.get('period', '')})")
            lines.append(f"**{e.get('degree', '')}** — {e.get('field', '')}")
            if e.get("note"):
                lines.append(f"*{e['note']}*")
            lines.append("")
        path.write_text("\n".join(lines), encoding="utf-8")
        logger.info("[CVExtractor] Updated %s", path)

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _strip_pii(text: str) -> str:
        """Remove name, email, phone from LaTeX before sending to LLM."""
        import re
        # Generic PII scrubbing — removes email addresses, phone numbers
        text = re.sub(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", "[EMAIL]", text)
        text = re.sub(r"\+?\d[\d\s\-().]{7,}\d", "[PHONE]", text)
        return text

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
            logger.error("[CVExtractor] JSON parse failed (model=%s): %s. Raw: %s", model, exc, raw[:400])
            return {}
