"""
HTML and PDF renderer for CVs.

Uses Jinja2 to render the HTML template from a CV data dict.
Uses Playwright to convert HTML → PDF.
"""

import json
import logging
import re
import subprocess
import sys
from pathlib import Path

from config import CVS_DIR, TEMPLATES_DIR

logger = logging.getLogger("main")

# Skill level heuristic: maps skill names to approx % bar fill
_SKILL_LEVELS = {
    "python": 90,
    "javascript": 60,
    "js": 60,
    "c++": 35,
    "cpp": 35,
    "sql": 75,
    "html": 70,
    "css": 65,
    "xml": 80,
    "go": 25,
    "matlab": 40,
    "rapid": 35,
    "excel": 50,
}


def skill_level(name: str) -> int:
    return _SKILL_LEVELS.get(name.lower(), 60)


def _parse_github(value: str) -> tuple[str, str]:
    """Return (username, normalized_url) from any github input format."""
    value = value.strip().rstrip("/")
    if "github.com" in value:
        username = value.split("github.com/")[-1].split("/")[0]
    else:
        username = value
    return username, f"github.com/{username}"


class HTMLRenderer:
    """Renders CV JSON dicts to HTML and PDF files."""

    def __init__(self, output_dir: Path = CVS_DIR, template_dir: Path = TEMPLATES_DIR):
        self.output_dir = output_dir
        self.template_dir = template_dir
        self._jinja = self._init_jinja()

    def _init_jinja(self):
        try:
            from jinja2 import Environment, FileSystemLoader
            env = Environment(
                loader=FileSystemLoader(str(self.template_dir)),
                autoescape=False,
            )
            env.globals["skill_level"] = skill_level
            return env
        except ImportError:
            logger.warning("Jinja2 not installed — HTML rendering disabled.")
            return None

    # ── Public ────────────────────────────────────────────────────────────────

    def render(
        self,
        cv_data: dict,
        folder_name: str,
        contact: dict = None,
        generate_pdf: bool = True,
    ) -> Path:
        """
        Render CV to <CVS_DIR>/<folder_name>/.
        Creates: cv_data.json, cv.html, cv.pdf (if Playwright available).
        Returns the folder path.
        """
        folder = self.output_dir / folder_name
        folder.mkdir(parents=True, exist_ok=True)

        # Save raw JSON
        json_path = folder / "cv_data.json"
        json_path.write_text(
            json.dumps(cv_data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info("[Renderer] Saved JSON: %s", json_path)

        # Merge contact info if provided
        cv_display = dict(cv_data)
        if contact:
            # name goes to the header, not the sidebar contact block
            sidebar_contact = {k: v for k, v in contact.items() if k != "name"}
            cv_display["contact"] = sidebar_contact
            if contact.get("name"):
                cv_display["name"] = contact["name"]
            # Extract github username → shown as "github: username" in header
            if contact.get("github"):
                nick, normalized = _parse_github(contact["github"])
                cv_display["github_nick"] = nick
                sidebar_contact["github"] = normalized

        # Render HTML
        html_path = folder / "cv.html"
        html_content = self._render_html(cv_display)
        html_path.write_text(html_content, encoding="utf-8")
        logger.info("[Renderer] Saved HTML: %s", html_path)

        # Generate PDF
        if generate_pdf:
            pdf_path = folder / "cv.pdf"
            self._html_to_pdf(html_path, pdf_path)

        print(f"[CV] Saved to: {folder}")
        return folder

    # ── HTML rendering ────────────────────────────────────────────────────────

    def _render_html(self, cv: dict) -> str:
        if self._jinja is None:
            return self._fallback_html(cv)
        try:
            template = self._jinja.get_template("cv_template.html")
            return template.render(cv=cv)
        except Exception as exc:
            logger.error("[Renderer] Jinja2 render failed: %s", exc)
            return self._fallback_html(cv)

    @staticmethod
    def _fallback_html(cv: dict) -> str:
        """Minimal HTML output when Jinja2 is unavailable."""
        lines = [
            "<!DOCTYPE html><html><head><meta charset='UTF-8'>",
            f"<title>{cv.get('name', 'CV')}</title></head><body>",
            f"<h1>{cv.get('name', '')}</h1>",
            f"<h2>{cv.get('tagline', '')}</h2>",
            f"<p>{cv.get('summary', '')}</p>",
        ]
        for exp in cv.get("experience", []):
            lines.append(f"<h3>{exp.get('title')} @ {exp.get('company')} ({exp.get('period')})</h3>")
            lines.append(f"<p>{exp.get('description', '')}</p>")
        lines.append("</body></html>")
        return "\n".join(lines)

    # ── PDF via Playwright ─────────────────────────────────────────────────────

    @staticmethod
    def _html_to_pdf(html_path: Path, pdf_path: Path) -> bool:
        """Convert HTML to PDF using Playwright. Returns True on success."""
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                page = browser.new_page()
                page.goto(f"file:///{html_path.as_posix()}", wait_until="networkidle")
                page.pdf(
                    path=str(pdf_path),
                    format="A4",
                    print_background=True,
                    # 8mm top  = breathing room at top of every page (incl. page 1)
                    # 10mm bottom = space claimed by the footer watermark
                    # The HTML min-height (279mm) = 297 - 8 - 10, so page 1 fits exactly
                    margin={
                        "top":    "8mm",
                        "right":  "0mm",
                        "bottom": "10mm",
                        "left":   "0mm",
                    },
                    display_header_footer=True,
                    # Empty header — top margin alone provides the clearance
                    header_template="<span></span>",
                    # Watermark footer centred
                    footer_template=(
                        "<div style='width:100%;text-align:center;"
                        "font-size:7pt;color:#b0b0b0;"
                        "font-family:Arial,sans-serif;padding-top:1mm'>"
                        "Generated with kilogrampaliwa&#x2019;s CV Maker"
                        "&nbsp;&nbsp;&#x00B7;&nbsp;&nbsp;"
                        "<span class='pageNumber'></span>"
                        " / "
                        "<span class='totalPages'></span>"
                        "</div>"
                    ),
                )
                browser.close()
            logger.info("[Renderer] PDF saved: %s", pdf_path)
            return True
        except ImportError:
            logger.warning("[Renderer] Playwright not installed — skipping PDF.")
        except Exception as exc:
            logger.error("[Renderer] PDF generation failed: %s", exc)
        return False
