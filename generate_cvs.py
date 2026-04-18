#!/usr/bin/env python3
"""
generate_cvs.py — LLM-powered CV generator for 4 job categories.

This is the primary entry point for the CV Maker system.

Pipeline:
  1. Load all user profile data (ProfileLoader)
  2. LLM interprets the profile and writes a Universal CV (not a copy-paste)
  3. For each of 4 categories: LLM checks current CV standards, then writes
     a category-tailored CV from the Universal CV
  4. Each CV is rendered as HTML + LaTeX
  5. LAST STEP: contact/PII details are added and all CVs are re-rendered

Usage:
  python generate_cvs.py                        Run full generation (all 4 categories)
  python generate_cvs.py --category data        Single category only
  python generate_cvs.py --no-latex             Skip LaTeX output
  python generate_cvs.py --no-pdf               Skip PDF generation
  python generate_cvs.py --skip-check           Skip online CV standards check
  python generate_cvs.py --force                Regenerate even if output exists

Categories:
  python_automation   Python Automation & Scripting
  data_engineering    Data Engineering
  ai_llm              AI / LLM Engineering
  backend             Backend Development
"""

import argparse
import io
import json
import logging
import sys
from pathlib import Path

# ── UTF-8 stdout on Windows ────────────────────────────────────────────────────
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from config import CVS_DIR, LOGS_DIR

LOGS_DIR.mkdir(parents=True, exist_ok=True)
CVS_DIR.mkdir(parents=True, exist_ok=True)

_root = logging.getLogger()
_root.setLevel(logging.DEBUG)
_fh = logging.FileHandler(LOGS_DIR / "main.log", encoding="utf-8")
_fh.setFormatter(logging.Formatter("%(asctime)s [%(name)s] [%(levelname)s] %(message)s"))
_ch = logging.StreamHandler()
_ch.setLevel(logging.WARNING)
_ch.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
_root.addHandler(_fh)
_root.addHandler(_ch)

logger = logging.getLogger("generate_cvs")

from llm import LLMClient
from user_data.raw_profile_reader import RawProfileReader
from hitl import HITLManager
from cv_generator.category_cv import CategoryCVGenerator
from cv_generator.html_renderer import HTMLRenderer
from cv_generator.latex_renderer import LaTeXRenderer
from cv_generator.cv_standards import check_cv_online_standards
from cv_generator.page_checker import PageFillChecker
from cv_generator.cv_verifier import CVVerifier

# ── 4 Job Categories ───────────────────────────────────────────────────────────
# Max 4, chosen for the strongest market fit based on the candidate's profile.
# Edit the name/description here to change how the LLM positions each CV.

CV_CATEGORIES = [
    {
        "id": "python_automation",
        "name": "Python Automation & Scripting",
        "description": (
            "Roles focused on Python scripting, workflow automation, tooling, CLI tools, "
            "data transformation, and process automation. The candidate is expected to "
            "replace manual work with reliable code. "
            "Core tech: Python, XML/JSON/CSV, Git, Bash, databases."
        ),
    },
    {
        "id": "data_engineering",
        "name": "Data Engineering",
        "description": (
            "ETL/ELT pipelines, data transformation, structured formats, SQL, "
            "database modeling, data quality. "
            "Core tech: Python, SQL, Pandas, SQLite/PostgreSQL, XML/JSON."
        ),
    },
    {
        "id": "ai_llm",
        "name": "AI / LLM Engineering",
        "description": (
            "Building production applications on top of LLMs: AI agents, prompt "
            "engineering, multi-model orchestration, RAG, cost optimisation. "
            "Practical AI over theoretical ML is preferred. "
            "Core tech: Python, OpenAI/Anthropic/OpenRouter APIs, agent frameworks, JSON."
        ),
    },
    {
        "id": "backend",
        "name": "Backend Development",
        "description": (
            "Server-side development, REST APIs, database-backed applications, "
            "authentication, deployment basics. Clean architecture and working "
            "knowledge of containers are expected. "
            "Core tech: Python, Django, REST APIs, SQL, Git, Docker basics."
        ),
    },
]

# ── Mandatory projects ─────────────────────────────────────────────────────────
# Projects that must appear in every CV regardless of category relevance.
# Each entry is a list of keywords — if ANY project title in the CV matches
# ANY keyword in a group, that group is considered covered.
# Unmatched groups are filled from the universal CV (appended last).

# Projects that must appear in every CV regardless of category relevance.
# Each sub-list is a keyword group: if ANY project title in the generated CV
# matches ANY keyword in the group, that group is satisfied.
# Add your own groups here — one group per "must-have" project type.
# Example: if you have a personal LLM tool, add keywords that describe it.
MANDATORY_PROJECT_GROUPS: list[list[str]] = [
    # Example: ensure at least one automation/scripting project is always included
    # ["automation", "script", "pipeline"],
    # Example: ensure a key personal project is never dropped
    # ["my-project-name", "my project", "myproject"],
]


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Generate 4 category-tailored CVs from your profile via LLM"
    )
    parser.add_argument(
        "--category",
        choices=[c["id"] for c in CV_CATEGORIES],
        help="Generate only one specific category",
    )
    parser.add_argument("--no-latex", action="store_true", help="Skip LaTeX output")
    parser.add_argument("--no-pdf", action="store_true", help="Skip HTML-to-PDF step")
    parser.add_argument(
        "--skip-check", action="store_true",
        help="Skip the CV quality standards check (faster, slightly lower quality)"
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Regenerate even if output folder already exists"
    )
    parser.add_argument(
        "--force-sidebar", action="store_true",
        help="Regenerate the locked sidebar (skills, languages, education, etc.)"
    )
    args = parser.parse_args()

    print("\n" + "=" * 65)
    print("  CV GENERATOR  —  LLM-powered, 4-category tailored CVs")
    print("=" * 65)
    print()

    # ── Components ─────────────────────────────────────────────────────────────
    llm = LLMClient()
    hitl = HITLManager()
    reader = RawProfileReader()     # reads raw input/*.md files only — no LLM pre-output
    html_renderer = HTMLRenderer()
    latex_renderer = LaTeXRenderer()
    generator = CategoryCVGenerator(llm, hitl, reader)
    page_checker = PageFillChecker(llm)
    verifier = CVVerifier(llm, hitl)

    categories = (
        [c for c in CV_CATEGORIES if c["id"] == args.category]
        if args.category
        else CV_CATEGORIES
    )

    # ─────────────────────────────────────────────────────────────────────────
    # STEP 1 — Universal CV
    # LLM reads the full profile, interprets it, and writes from scratch.
    # No copy-pasting — new descriptions that are factually accurate.
    # ─────────────────────────────────────────────────────────────────────────
    print("STEP 1/3  Generate Universal CV")
    print("─" * 55)
    print("  LLM reads your profile and writes a market-ready CV.")
    print("  Descriptions are rewritten — facts stay, wording is new.\n")

    raw_profile = reader.to_prompt()   # read once, reused by all verification calls

    _universal_json_existed = (CVS_DIR / "universal" / "cv_data.json").exists()
    universal_cv = _load_or_generate_universal(
        generator, html_renderer, latex_renderer,
        page_checker=page_checker,
        skip_latex=args.no_latex, skip_pdf=args.no_pdf,
        force=args.force,
    )

    # Accuracy check — only when freshly generated (not loaded from cache)
    if args.force or not _universal_json_existed:
        verifier.verify(universal_cv, raw_profile, label="Universal CV")

    # Sidebar lock — generated once, never changed unless --force-sidebar
    sidebar = _load_or_save_sidebar(universal_cv, force=args.force_sidebar)
    _apply_sidebar(universal_cv, sidebar)

    print(f"\n  Universal CV ready: {CVS_DIR / 'universal'}\n")

    # ─────────────────────────────────────────────────────────────────────────
    # STEP 2 — CV Standards Check
    # LLM researches what hiring managers look for in 2025 for each category.
    # The output feeds back into category CV generation.
    # ─────────────────────────────────────────────────────────────────────────
    standards_map: dict[str, dict] = {}
    if not args.skip_check:
        print("STEP 2/3  CV Quality Standards Check")
        print("─" * 55)
        print("  LLM checks what makes a strong CV for each category.")
        print("  This informs how each category CV is positioned.\n")
        for cat in categories:
            print(f"  Checking standards: {cat['name']} ...", end="", flush=True)
            standards = check_cv_online_standards(llm, cat)
            standards_map[cat["id"]] = standards
            req_count = len(standards.get("key_requirements", []))
            print(f" ({req_count} requirements found)")
        print()
    else:
        print("STEP 2/3  Standards check skipped (--skip-check)\n")

    # ─────────────────────────────────────────────────────────────────────────
    # STEP 3 — Category CVs
    # Universal CV is adapted per category, using the standards as a guide.
    # ─────────────────────────────────────────────────────────────────────────
    print("STEP 3/3  Generate Category CVs")
    print("─" * 55)
    print()

    generated: list[tuple[dict, dict, str]] = []
    for cat in categories:
        folder_name = f"category_{cat['id']}"
        folder = CVS_DIR / folder_name

        if not args.force and (folder / "cv_data.json").exists():
            print(f"  [{cat['name']}]  already exists — syncing sidebar and re-rendering ...")
            cv_data = json.loads((folder / "cv_data.json").read_text(encoding="utf-8"))
            _apply_sidebar(cv_data, sidebar)
            # Top up projects even on cached CVs
            cv_data = _ensure_min_projects(cv_data, universal_cv, minimum=6)
            cv_data = _ensure_mandatory_projects(cv_data, universal_cv)
            html_renderer.render(cv_data, folder_name, contact=None,
                                 generate_pdf=not args.no_pdf)
            if not args.no_latex:
                latex_renderer.render(cv_data, folder_name, contact=None)
            print(f"    -> {folder}")
            generated.append((cat, cv_data, folder_name))
            continue

        print(f"  [{cat['name']}]")
        standards = standards_map.get(cat["id"])
        cv_data = generator.generate_category(universal_cv, cat, standards)

        # Accuracy check against raw profile
        verifier.verify(cv_data, raw_profile, label=cat["name"])

        # Lock in the sidebar — same across every version
        _apply_sidebar(cv_data, sidebar)

        # Ensure at least 6 projects — top up from universal CV if LLM included fewer
        cv_data = _ensure_min_projects(cv_data, universal_cv, minimum=6)
        # Mandatory projects must always appear (appended last if missing)
        cv_data = _ensure_mandatory_projects(cv_data, universal_cv)

        # Render HTML first (no PDF yet — we may need to expand content)
        folder_path = html_renderer.render(cv_data, folder_name, contact=None, generate_pdf=False)
        html_path = folder_path / "cv.html"

        # Page-fill check: if last page < 70% full, add more projects and re-render
        if not args.no_pdf:
            for attempt in range(2):
                result = page_checker.check(html_path)
                pct = result.get("fill_percent", 100)
                print(f"    fill check: {pct}% {'OK' if not result['needs_more'] else '— adding more content'}")
                if not result["needs_more"]:
                    break
                deficit = 60 - pct
                extra = max(1, deficit // 10)          # conservative: add 1-2 projects at a time
                target = len(cv_data.get("projects", [])) + extra
                target = min(target, 10)               # hard cap at 10
                cv_data = _ensure_min_projects(cv_data, universal_cv, minimum=target)
                html_renderer.render(cv_data, folder_name, contact=None, generate_pdf=False)

        # Generate final PDF from the (possibly expanded) HTML
        if not args.no_pdf:
            HTMLRenderer._html_to_pdf(html_path, folder_path / "cv.pdf")

        if not args.no_latex:
            latex_renderer.render(cv_data, folder_name, contact=None)

        print(f"    -> {folder}\n")
        generated.append((cat, cv_data, folder_name))

    # ─────────────────────────────────────────────────────────────────────────
    # LAST STEP — Add Contact / PII
    # Personal data is NEVER used before this point.
    # It goes directly into the rendered output files — not into the DB.
    # ─────────────────────────────────────────────────────────────────────────
    print()
    print("=" * 65)
    print("  LAST STEP  Add Contact Details (Personal Data)")
    print("=" * 65)
    print()
    print("  Your name, email, phone, and links are added ONLY here.")
    print("  They are NOT stored anywhere — only written to the output files.\n")

    if hitl.confirm("Add contact details to all CVs now?", default=True):
        contact = _ask_contact()
        if contact:
            print("\n  Re-rendering all CVs with contact info...\n")
            # Universal CV
            html_renderer.render(
                universal_cv, "universal", contact=contact,
                generate_pdf=not args.no_pdf,
            )
            if not args.no_latex:
                latex_renderer.render(universal_cv, "universal", contact=contact)
            print(f"  Universal CV  updated")

            # Category CVs
            for cat, cv_data, folder_name in generated:
                html_renderer.render(
                    cv_data, folder_name, contact=contact,
                    generate_pdf=not args.no_pdf,
                )
                if not args.no_latex:
                    latex_renderer.render(cv_data, folder_name, contact=contact)
                print(f"  {cat['name']}  updated")
        else:
            print("  No contact info entered — CVs saved without PII.")
    else:
        print("  Skipped — CVs saved without contact info.")

    # ── Summary ───────────────────────────────────────────────────────────────
    print()
    print("=" * 65)
    print("  DONE")
    print("=" * 65)
    print()
    print(f"  Universal CV     {CVS_DIR / 'universal'}")
    for cat, _, folder_name in generated:
        print(f"  {cat['name']:<35s}  {CVS_DIR / folder_name}")
    print()
    print("  Each folder contains:")
    print("    cv_data.json  structured data (source of truth)")
    print("    cv.html       styled HTML — open in browser, print to PDF")
    print("    cv.tex        LaTeX source — edit and compile with pdflatex")
    if not args.no_pdf:
        print("    cv.pdf        print-ready PDF (via Playwright)")
    print()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _load_or_generate_universal(
    generator: CategoryCVGenerator,
    html_renderer: HTMLRenderer,
    latex_renderer: LaTeXRenderer,
    page_checker: PageFillChecker,
    skip_latex: bool,
    skip_pdf: bool,
    force: bool,
) -> dict:
    """Generate or load existing Universal CV."""
    folder = CVS_DIR / "universal"
    json_path = folder / "cv_data.json"

    if not force and json_path.exists():
        print(f"  Universal CV already exists — loading from {json_path}")
        print("  (Use --force to regenerate)\n")
        return json.loads(json_path.read_text(encoding="utf-8"))

    universal_cv = generator.generate_universal()
    folder_path = html_renderer.render(universal_cv, "universal", contact=None, generate_pdf=False)
    html_path = folder_path / "cv.html"

    if not skip_pdf:
        result = page_checker.check(html_path)
        pct = result.get("fill_percent", 100)
        print(f"    fill check: {pct}% {'OK' if not result['needs_more'] else '— CV is sparse, consider --force to regenerate'}")
        HTMLRenderer._html_to_pdf(html_path, folder_path / "cv.pdf")

    if not skip_latex:
        latex_renderer.render(universal_cv, "universal", contact=None)
    return universal_cv


_SIDEBAR_FIELDS = ("skills", "languages", "certifications", "personal_strengths", "education")
_SIDEBAR_PATH = CVS_DIR / "sidebar_lock.json"


def _load_or_save_sidebar(universal_cv: dict, force: bool = False) -> dict:
    """
    Return the locked sidebar data.
    On first run (or --force-sidebar) it is extracted from universal_cv and saved.
    On subsequent runs the saved file is used unchanged.
    """
    if not force and _SIDEBAR_PATH.exists():
        sidebar = json.loads(_SIDEBAR_PATH.read_text(encoding="utf-8"))
        print(f"  Sidebar: loaded from lock ({_SIDEBAR_PATH.name}) — use --force-sidebar to regenerate")
        return sidebar

    sidebar = {f: universal_cv[f] for f in _SIDEBAR_FIELDS if f in universal_cv}
    _SIDEBAR_PATH.write_text(json.dumps(sidebar, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  Sidebar: {'regenerated' if force else 'saved'} → {_SIDEBAR_PATH}")
    return sidebar


def _apply_sidebar(cv_data: dict, sidebar: dict) -> None:
    """Overwrite sidebar fields in-place from the locked sidebar."""
    for field, value in sidebar.items():
        cv_data[field] = value


def _ensure_min_projects(cv_data: dict, universal_cv: dict, minimum: int) -> dict:
    """
    Top up cv_data["projects"] from universal_cv until we have at least `minimum`.
    Uses word-overlap similarity to detect renamed duplicates (LLM often renames
    existing projects when adapting for a category).
    """
    current = cv_data.get("projects", [])
    if len(current) >= minimum:
        return cv_data
    current_titles = [p.get("title", "") for p in current]
    extras = [
        p for p in universal_cv.get("projects", [])
        if not _project_is_duplicate(p.get("title", ""), current_titles)
    ]
    cv_data["projects"] = current + extras[: minimum - len(current)]
    return cv_data


_TITLE_STOPWORDS = {"a", "the", "for", "and", "of", "to", "in", "with", "at", "by", "an",
                    "on", "from", "into", "via", "using", "based", "system", "tool", "suite"}


def _title_keywords(title: str) -> set[str]:
    import re
    words = re.split(r"[\W_]+", title.lower())
    return {w for w in words if len(w) > 2 and w not in _TITLE_STOPWORDS}


def _project_is_duplicate(new_title: str, existing_titles: list[str]) -> bool:
    new_kw = _title_keywords(new_title)
    if not new_kw:
        return False
    # Short titles (1-2 keywords) need only 1 match; longer titles need 2.
    threshold = 1 if len(new_kw) <= 2 else 2
    for existing in existing_titles:
        overlap = new_kw & _title_keywords(existing)
        if len(overlap) >= threshold:
            return True
    return False


def _ensure_mandatory_projects(cv_data: dict, universal_cv: dict) -> dict:
    """
    Guarantee that every mandatory project group is represented.
    Missing groups are sourced from universal_cv and appended at the end.
    Already-present projects (even renamed by LLM) are detected via substring match.
    """
    current = cv_data.get("projects", [])
    current_titles_lower = [p.get("title", "").lower() for p in current]

    def _group_covered(keywords: list[str]) -> bool:
        return any(
            any(kw in title for kw in keywords)
            for title in current_titles_lower
        )

    to_add = []
    for keywords in MANDATORY_PROJECT_GROUPS:
        if _group_covered(keywords):
            continue
        match = next(
            (p for p in universal_cv.get("projects", [])
             if any(kw in p.get("title", "").lower() for kw in keywords)),
            None,
        )
        if match:
            to_add.append(match)
            current_titles_lower.append(match.get("title", "").lower())

    if to_add:
        cv_data["projects"] = current + to_add
    return cv_data


def _ask_contact() -> dict:
    """
    Ask for contact details interactively.
    PII — entered once at the end and not stored.
    """
    print("  Enter your details (press Enter to skip any field):\n")
    fields = [
        ("name",     "Full Name"),
        ("email",    "Email"),
        ("phone",    "Phone"),
        ("linkedin", "LinkedIn URL"),
        ("location", "Location (e.g. Wroclaw, Poland)"),
        ("github",   "GitHub username (e.g. kilogrampaliwa — shows as 'github: ...' in CV header)"),
    ]
    contact = {}
    for key, label in fields:
        try:
            val = input(f"    {label}: ").strip()
        except (EOFError, KeyboardInterrupt):
            val = ""
        if val:
            contact[key] = val
    return contact


if __name__ == "__main__":
    main()
