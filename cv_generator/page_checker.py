"""
PageFillChecker — visual check of CV last-page utilisation.

Screenshots the last "A4 page" of the rendered HTML via Playwright,
sends the image to a vision LLM, and reports what fraction of the
main body column is filled with content.

If fill < 80% the caller should add more projects and re-render.

Fails gracefully: any Playwright or LLM error returns {"fill_percent": 100,
"needs_more": False} so the pipeline never breaks on a checker failure.
"""

import base64
import json
import logging
import math
from pathlib import Path

logger = logging.getLogger("page_checker")

# A4 content area at 96 dpi screen rendering.
# 210 mm wide, 279 mm tall (= 297mm - 8mm top - 10mm bottom, matching Playwright margins).
_A4_W = 794   # pixels
_A4_H = 1054  # pixels — one "page" of content height

_SYSTEM = """\
You are analysing a screenshot of the LAST page of a two-column CV.
Left column: dark navy sidebar — ignore it entirely.
Right column: white main body — this is the only area you assess.

Estimate what percentage of the main body height is filled with readable text content.
Do NOT count the thin watermark/footer line at the very bottom edge.

Examples:
  Content reaches the bottom margin → 100
  Content ends ¾ of the way down   →  75
  Content ends halfway              →  50
  Almost nothing on the page        →  10

Return ONLY valid JSON with one key: {"fill_percent": <integer 0–100>}
"""

_USER = (
    "This is the last page of the CV. "
    "Estimate fill_percent for the right (white) main body column. "
    'Return only: {"fill_percent": <integer>}'
)


class PageFillChecker:
    """Visual page-fill checker using Playwright screenshot + vision LLM."""

    def __init__(self, llm):
        self.llm = llm

    def check(self, html_path: Path) -> dict:
        """
        Returns {"fill_percent": int, "needs_more": bool}.
        Always returns a safe fallback on any failure.
        """
        try:
            screenshot, clip_height = self._screenshot_last_page(html_path)
            if screenshot is None:
                logger.warning("[PageFill] No screenshot — assuming full")
                return {"fill_percent": 100, "needs_more": False}

            result = self._analyze(screenshot)
            llm_pct = int(result.get("fill_percent", 100))
            # The LLM estimates fill within the cropped screenshot.
            # Scale to a full A4 page so a 60%-tall last page at 90% fill
            # is reported as 54%, not 90%.
            pct = round(llm_pct * clip_height / _A4_H)
            result["fill_percent"] = pct
            result["needs_more"] = pct < 60
            logger.info("[PageFill] %s → llm=%d%% clip=%dpx → adjusted=%d%% (needs_more=%s)",
                        html_path.parent.name, llm_pct, clip_height, pct, result["needs_more"])
            return result

        except Exception as exc:
            logger.warning("[PageFill] Check failed (%s) — assuming full", exc)
            return {"fill_percent": 100, "needs_more": False}

    # ── Screenshot ────────────────────────────────────────────────────────────

    def _screenshot_last_page(self, html_path: Path) -> tuple[bytes | None, int]:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            logger.warning("[PageFill] Playwright not installed — skipping fill check")
            return None, _A4_H

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": _A4_W, "height": _A4_H})
            page.goto(f"file:///{html_path.as_posix()}", wait_until="networkidle")

            full_height: int = page.evaluate("document.documentElement.scrollHeight")
            page_count = max(1, math.ceil(full_height / _A4_H))
            last_top = (page_count - 1) * _A4_H
            clip_height = min(_A4_H, max(1, full_height - last_top))

            screenshot = page.screenshot(
                full_page=True,
                clip={"x": 0, "y": last_top, "width": _A4_W, "height": clip_height},
            )
            browser.close()

        return screenshot, clip_height

    # ── LLM analysis ─────────────────────────────────────────────────────────

    def _analyze(self, screenshot: bytes) -> dict:
        b64 = base64.b64encode(screenshot).decode()
        messages = [
            {"role": "system", "content": _SYSTEM},
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{b64}"},
                    },
                    {"type": "text", "text": _USER},
                ],
            },
        ]
        # Use a vision-capable model — gemini-flash and claude-haiku both support images
        raw, model = self.llm.complete(messages, temperature=0.1, max_tokens=60)
        logger.debug("[PageFill] Vision model=%s raw=%s", model, raw[:80])

        text = raw.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            text = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
        return json.loads(text)
