"""
Human In The Loop (HITL) manager.

Per using_llm_rules.md: any operation that changes data / calls expensive API
must be approved by the human before proceeding.

Exclusions (no HITL needed):
 - cheap/free models for few tokens
 - generic extensions following already known rules
"""

import logging
import sys
from typing import Any, Callable, Optional

logger = logging.getLogger("main")


class HITLManager:
    """Presents decisions to the user and waits for approval."""

    # ── Simple yes/no confirm ─────────────────────────────────────────────────

    def confirm(self, message: str, default: bool = False) -> bool:
        """
        Ask user yes/no. Returns True if approved.
        default=False means Enter → No (safe default).
        """
        hint = "[y/N]" if not default else "[Y/n]"
        try:
            answer = input(f"\n[HITL] {message} {hint}: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\n[HITL] Interrupted — treating as NO.")
            return False
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        return default

    def confirm_with_note(self, message: str, default: bool = False) -> tuple[bool, str]:
        """
        Ask yes/no. Only if yes, ask for an optional correction note.
        Returns (approved, note_text).
        """
        approved = self.confirm(message, default=default)
        note = ""
        if approved:
            try:
                note = input("  Correction (what's correct — press Enter to skip): ").strip()
            except (EOFError, KeyboardInterrupt):
                pass
            if note:
                logger.info("HITL note: %s", note)
        return approved, note

    # ── Review list of items before batch action ──────────────────────────────

    def review_list(
        self,
        title: str,
        items: list[dict],
        display_keys: list[str],
        action_label: str = "Proceed",
    ) -> bool:
        """
        Show a numbered list of items and ask for confirmation to proceed.
        items: list of dicts
        display_keys: which keys to show per item
        Returns True if approved.
        """
        print(f"\n{'='*60}")
        print(f"[HITL] {title}")
        print(f"{'='*60}")
        for i, item in enumerate(items, 1):
            parts = [f"{k}={item.get(k, '-')!r}" for k in display_keys if k in item]
            print(f"  {i:>3}. {', '.join(parts)}")
        print(f"{'='*60}")
        print(f"  Total: {len(items)} items")
        return self.confirm(f"{action_label}?", default=False)

    # ── Review single item ────────────────────────────────────────────────────

    def review_item(self, title: str, data: dict, action_label: str = "Save") -> bool:
        """Show a single dict and ask for confirmation."""
        print(f"\n{'='*60}")
        print(f"[HITL] {title}")
        print(f"{'='*60}")
        for k, v in data.items():
            val_str = str(v)
            if len(val_str) > 200:
                val_str = val_str[:200] + " …"
            print(f"  {k}: {val_str}")
        print(f"{'='*60}")
        return self.confirm(f"{action_label}?", default=False)

    # ── Wrap a callable with HITL guard ──────────────────────────────────────

    def guarded(
        self,
        action: Callable,
        message: str,
        *args,
        skip_hitl: bool = False,
        **kwargs,
    ) -> Optional[Any]:
        """
        Call action(*args, **kwargs) only if user approves.
        If skip_hitl=True, executes without asking (for cheap/trivial ops).
        Returns the action's return value or None if rejected.
        """
        if skip_hitl or self.confirm(message):
            return action(*args, **kwargs)
        logger.info("HITL rejected: %s", message)
        return None
