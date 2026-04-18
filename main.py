"""
CV Maker — entry point for profile preparation commands.

For CV generation, use generate_cvs.py instead:
  python generate_cvs.py

This file handles the profile setup pipeline:
  python main.py parse-cv           Parse old LaTeX CV -> structured JSON
  python main.py enrich-profile     LLM synthesise full enriched profile
  python main.py status             Show DB / CV stats
"""

import argparse
import io
import logging
import sys
from pathlib import Path

# ── Force UTF-8 stdout on Windows ─────────────────────────────────────────────
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from config import LOG_MAIN, LOGS_DIR

LOGS_DIR.mkdir(parents=True, exist_ok=True)
_root_logger = logging.getLogger()
_root_logger.setLevel(logging.DEBUG)
_fh = logging.FileHandler(LOG_MAIN, encoding="utf-8")
_fh.setFormatter(logging.Formatter("%(asctime)s [%(name)s] [%(levelname)s] %(message)s"))
_ch = logging.StreamHandler()
_ch.setLevel(logging.WARNING)
_ch.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
_root_logger.addHandler(_fh)
_root_logger.addHandler(_ch)

logger = logging.getLogger("main")

from database import DBManager
from hitl import HITLManager
from llm import LLMClient
from user_data import ProfileLoader, CVExtractor, ProfileEnricher


def build_components():
    db = DBManager()
    hitl = HITLManager()
    llm = LLMClient()
    profile = ProfileLoader()
    profile.load()
    return db, hitl, llm, profile


# ── Commands ───────────────────────────────────────────────────────────────────

def cmd_parse_cv(args):
    """Use LLM to parse old LaTeX CV into structured JSON."""
    db, hitl, llm, profile = build_components()
    print("\n" + "=" * 60)
    print("CV PARSER — extract structured data from old LaTeX CV")
    print("=" * 60)
    extractor = CVExtractor(llm, hitl)
    result = extractor.run(include_pii=getattr(args, "pii", False))
    if result:
        print(f"\nExtracted: {len(result.get('work_experience', []))} jobs, "
              f"{len(result.get('education', []))} education entries.")
    else:
        print("\nExtraction failed or cancelled.")


def cmd_enrich_profile(args):
    """Use LLM to synthesise all profile data into an enriched profile JSON."""
    db, hitl, llm, profile = build_components()
    print("\n" + "=" * 60)
    print("PROFILE ENRICHER — LLM synthesis of all profile data")
    print("=" * 60)
    enricher = ProfileEnricher(llm, hitl, profile)
    result = enricher.run(force=getattr(args, "force", False))
    if result:
        print(f"\nEnriched profile saved.")
        print(f"  Summary: {(result.get('professional_summary') or '')[:100]}...")
    else:
        print("\nEnrichment failed or cancelled.")


def cmd_status(args):
    db, _, _, _ = build_components()
    _print_db_stats(db)


def _print_db_stats(db: DBManager):
    from config import CVS_DIR
    cvs = db.get_cvs()
    print(f"\n{'=' * 40}")
    print("STATUS")
    print(f"{'=' * 40}")
    print(f"  CVs in DB:  {len(cvs)}")
    if cvs:
        for cv in cvs:
            print(f"    [{cv['id']}] {cv['cv_type']} — {cv['name']}")

    print(f"\n  Output folder: {CVS_DIR}")
    folders = sorted(CVS_DIR.iterdir()) if CVS_DIR.exists() else []
    for folder in folders:
        if folder.is_dir():
            files = [f.name for f in folder.iterdir()]
            print(f"    {folder.name}/  ({', '.join(files)})")
    print(f"{'=' * 40}")


# ── CLI ────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description=(
            "CV Maker — profile preparation.\n"
            "For CV generation run: python generate_cvs.py"
        )
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # parse-cv
    p_parse_cv = sub.add_parser("parse-cv", help="LLM-parse old LaTeX CV -> structured JSON")
    p_parse_cv.add_argument("--pii", action="store_true", help="Include name/contact in LLM prompt (HITL)")
    p_parse_cv.add_argument("--force", action="store_true", help="Re-parse even if JSON already exists")

    # enrich-profile
    p_enrich = sub.add_parser("enrich-profile", help="LLM synthesis of all profile data")
    p_enrich.add_argument("--force", action="store_true", help="Regenerate even if enriched_profile.json exists")

    # status
    sub.add_parser("status", help="Show CV output stats")

    args = parser.parse_args()

    commands = {
        "parse-cv":       cmd_parse_cv,
        "enrich-profile": cmd_enrich_profile,
        "status":         cmd_status,
    }
    commands[args.command](args)


if __name__ == "__main__":
    main()
