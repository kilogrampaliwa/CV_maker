"""
CVVerifier — cross-checks generated CV JSON against the candidate's raw notes.

Only CRITICAL concerns are shown to the user (minor ones are silently logged).
Dismissed concerns are remembered for the session so the same flag is never
shown twice.
When the user confirms an issue and provides a note, the fix is applied
directly to cv_data in-place before continuing.
"""

import json
import logging
import re

logger = logging.getLogger("cv_verifier")

_YEAR_RE = re.compile(r"\b(20\d{2})\b")


class CVVerifier:
    def __init__(self, llm, hitl):
        self.llm = llm
        self.hitl = hitl
        self._dismissed: set[str] = set()

    def verify(self, cv_data: dict, raw_profile: str, label: str = "CV") -> bool:
        """
        Check cv_data for claims that contradict raw_profile.
        Confirmed issues with a note are patched in cv_data immediately.
        Always returns True unless user explicitly chooses to stop and regenerate.
        """
        logger.info("[Verifier] Checking %s for accuracy", label)

        user_content = (
            "## Raw candidate notes (ground truth)\n\n"
            f"{raw_profile}\n\n"
            "## Generated CV JSON (to verify)\n\n"
            f"```json\n{json.dumps(cv_data, ensure_ascii=False, indent=2)}\n```\n\n"
            "Check now. Return ONLY the JSON array."
        )

        try:
            raw, model = self.llm.complete_with_prompt(
                "cv_verifier.md",
                user_content=user_content,
                task="role_cv",
                max_tokens=1024,
                temperature=0.2,
            )
        except Exception as exc:
            logger.warning("[Verifier] LLM call failed (%s) — skipping check", exc)
            return True

        concerns = _parse_concerns(raw, model)

        for c in concerns:
            if c.get("severity") != "critical":
                logger.info("[Verifier] minor (auto-dismissed): %s — %s",
                            c.get("item", "?"), c.get("claim", "")[:80])

        critical = [c for c in concerns if c.get("severity") == "critical"]
        new_critical = [c for c in critical if _concern_key(c) not in self._dismissed]

        if not new_critical:
            print(f"  Accuracy check: OK — {label}")
            return True

        print(f"\n  Accuracy check — {label}: {len(new_critical)} critical concern(s)")
        print(f"  {'='*56}")

        unresolved = []
        for c in new_critical:
            print(f"\n  [CRITICAL] {c.get('item', '?')} / {c.get('section', '?')}")
            print(f"    Claim : {c.get('claim', '')}")
            print(f"    Reason: {c.get('reason', '')}")

            if _is_missing_data(c):
                # Notes don't have this value — ask user to supply it directly
                try:
                    value = input("  Your notes don't have this — what's the correct value? "
                                  "(press Enter to keep as-is): ").strip()
                except (EOFError, KeyboardInterrupt):
                    value = ""
                if value:
                    applied = _apply_fix(cv_data, c, value)
                    if applied:
                        print(f"  Fixed: {applied}")
                        self._dismissed.add(_concern_key(c))
                    else:
                        print(f"  Noted (could not auto-fix): {value}")
                        unresolved.append(c)
                else:
                    print("  Kept as-is.")
                    self._dismissed.add(_concern_key(c))
            else:
                is_real, note = self.hitl.confirm_with_note(
                    "Real issue in the generated CV?", default=False
                )
                if is_real:
                    if note:
                        applied = _apply_fix(cv_data, c, note)
                        if applied:
                            print(f"  Fixed: {applied}")
                            self._dismissed.add(_concern_key(c))
                        else:
                            print(f"  Noted (could not auto-fix): {note}")
                            unresolved.append(c)
                    else:
                        unresolved.append(c)
                else:
                    self._dismissed.add(_concern_key(c))

        print(f"\n  {'='*56}")

        if not unresolved:
            print(f"  All concerns resolved — continuing with {label}.")
            return True

        print(f"\n  {len(unresolved)} unresolved issue(s).")
        stop = self.hitl.confirm(
            "Stop and regenerate? (No = continue with known issues)",
            default=False,
        )
        return not stop


_MISSING_PHRASES = (
    "not specify", "not specified", "not present in the notes", "not mentioned",
    "notes do not", "notes don't", "no date", "no year", "not in the notes",
    "not provided", "notes are silent", "missing from the notes",
)


def _is_missing_data(concern: dict) -> bool:
    """True when the notes simply don't contain this value (hallucinated gap)."""
    reason = concern.get("reason", "").lower()
    return any(phrase in reason for phrase in _MISSING_PHRASES)


def _apply_fix(cv_data: dict, concern: dict, note: str) -> str | None:
    """
    Try to patch cv_data in-place based on the concern + user note.
    Returns a human-readable description of what was changed, or None if not applicable.
    """
    section = concern.get("section", "")
    item = concern.get("item", "").lower()
    claim = concern.get("claim", "")

    note_years = _YEAR_RE.findall(note)
    claim_years = _YEAR_RE.findall(claim)

    # ── Project period fix ────────────────────────────────────────────────────
    if section == "projects" and note_years and claim_years:
        projects = cv_data.get("projects", [])
        for p in projects:
            if item in p.get("title", "").lower():
                old_period = p.get("period", "")
                new_period = old_period
                # Replace every wrong year in the period with the corrected one
                for wrong in claim_years:
                    if wrong not in note_years:
                        replacement = note_years[0]
                        new_period = new_period.replace(wrong, replacement)
                # Also handle "Present" / "present" preservation
                if "present" in note.lower() and "present" not in new_period.lower():
                    new_period = new_period.split("–")[0].strip() + "–Present"
                if new_period != old_period:
                    p["period"] = new_period
                    logger.info("[Verifier] Fixed period: %s  %s → %s",
                                p.get("title"), old_period, new_period)
                    return f"{p.get('title')} period: {old_period} → {new_period}"

    # ── Experience period fix ─────────────────────────────────────────────────
    if section == "experience" and note_years and claim_years:
        for exp in cv_data.get("experience", []):
            if item in exp.get("title", "").lower() or item in exp.get("company", "").lower():
                old_period = exp.get("period", "")
                new_period = old_period
                for wrong in claim_years:
                    if wrong not in note_years:
                        new_period = new_period.replace(wrong, note_years[0])
                if new_period != old_period:
                    exp["period"] = new_period
                    logger.info("[Verifier] Fixed experience period: %s  %s → %s",
                                exp.get("title"), old_period, new_period)
                    return f"{exp.get('title')} period: {old_period} → {new_period}"

    return None


def _concern_key(c: dict) -> str:
    return f"{c.get('item', '')}|{c.get('claim', '')[:60]}"


def _parse_concerns(raw: str, model: str) -> list[dict]:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        text = (
            "\n".join(lines[1:-1])
            if lines[-1].strip() == "```"
            else "\n".join(lines[1:])
        )
    try:
        result = json.loads(text)
        return result if isinstance(result, list) else []
    except json.JSONDecodeError:
        logger.warning("[Verifier] Could not parse concerns JSON — model=%s raw=%s",
                       model, raw[:200])
        return []
