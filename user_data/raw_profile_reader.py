"""
RawProfileReader — assembles a source-of-truth prompt from raw user input files.

WHY THIS EXISTS:
  The old ProfileLoader.to_cv_writer_prompt() passed enriched_profile.json to
  the LLM. That JSON was already written by a previous LLM run, so the next
  model just copy-pasted it. This module fixes that by reading ONLY the raw,
  unpolished notes the user wrote themselves — forcing the LLM to actually
  interpret and write new content.

WHAT IT READS (all from user_data_folders/*/input/*.md):
  - programming languages         (abilities/input/programing_languages.md)
  - technologies & tools          (abilities/input/known_technologies.md)
  - other tech abilities          (abilities/input/other_technological_ablities.md)
  - personal abilities            (abilities/input/personal_abilities.md)
  - education                     (education/input/education.md)
  - work experience               (work_experience/input/work_experience.md)
  - projects — academic           (projects/input/academics.md)
  - projects — hobby/educational  (projects/input/educational.md)
  - projects — work               (projects/input/job.md)
  - aspired roles                 (roles_aspired/input/roles_i_would_like.md)
  - who I am note                 (whoami.md)

WHAT IT NEVER READS:
  - enriched_profile.json         (already LLM-generated — would cause copy-paste)
  - old_cv/old_cv_from_latex.txt  (pre-formatted CV text — would cause copy-paste)
  - *_structured.json             (LLM-structured intermediaries)

Lines starting with & are stripped (profile-loader convention for comments/metadata).
"""

import logging
from pathlib import Path

from config import USER_DATA_DIR

logger = logging.getLogger("raw_profile_reader")


class RawProfileReader:
    """
    Reads only raw user-written .md files and assembles them into a single
    source-of-truth text block for the CV writer LLM.
    """

    def __init__(self, data_dir: Path = USER_DATA_DIR):
        self.data_dir = data_dir

    # ── Public ────────────────────────────────────────────────────────────────

    def to_prompt(self) -> str:
        """
        Return a single text block containing everything the LLM needs to
        write a new CV from scratch. No pre-written CV text included.
        """
        sections = []

        # 1. Who am I note (raw user note)
        whoami = self._read("whoami.md")
        if whoami:
            sections.append(self._section("CANDIDATE'S OWN NOTE", whoami))

        # 2. Aspired roles — what they're looking for
        roles = self._read("roles_aspired/input/roles_i_would_like.md")
        if roles:
            sections.append(self._section("TARGET ROLES (candidate's own words)", roles))

        # 3. Work experience (raw notes — not the structured JSON)
        work = self._read("work_experience/input/work_experience.md")
        if work:
            sections.append(self._section("WORK EXPERIENCE (raw notes)", work))

        # 4. Projects — work projects
        job_projects = self._read("projects/input/job.md")
        if job_projects:
            sections.append(self._section("PROJECTS — Work", job_projects))

        # 5. Projects — academic thesis
        academic_projects = self._read("projects/input/academics.md")
        if academic_projects:
            sections.append(self._section("PROJECTS — Academic / Thesis", academic_projects))

        # 6. Projects — hobby / educational
        hobby_projects = self._read("projects/input/educational.md")
        if hobby_projects:
            sections.append(self._section("PROJECTS — Hobby & Educational", hobby_projects))

        # 7. Programming languages
        prog_langs = self._read("abilities/input/programing_languages.md")
        if prog_langs:
            sections.append(self._section("PROGRAMMING LANGUAGES (self-assessed)", prog_langs))

        # 8. Technologies & frameworks
        techs = self._read("abilities/input/known_technologies.md")
        if techs:
            sections.append(self._section("TECHNOLOGIES & TOOLS (self-assessed)", techs))

        # 9. Other tech abilities (CAD, hardware, etc.)
        other_tech = self._read("abilities/input/other_technological_ablities.md")
        if other_tech:
            sections.append(self._section("OTHER TECHNICAL ABILITIES", other_tech))

        # 10. Personal abilities / soft skills
        personal = self._read("abilities/input/personal_abilities.md")
        if personal:
            sections.append(self._section("PERSONAL ABILITIES (candidate's own words)", personal))

        # 11. Education
        education = self._read("education/input/education.md")
        if education:
            sections.append(self._section("EDUCATION", education))

        return "\n\n" + "\n\n".join(sections)

    def get_roles(self) -> list[str]:
        """
        Return a list of aspired role names (section headings from roles file).
        Used to populate the 4-category selection.
        """
        text = self._read("roles_aspired/input/roles_i_would_like.md")
        if not text:
            return []
        roles = []
        for line in text.splitlines():
            if line.startswith("## "):
                role = line.lstrip("# ").strip()
                if role and role.lower() != "roles i'm looking for":
                    roles.append(role)
        return roles

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _read(self, rel_path: str) -> str:
        """Read a file relative to data_dir, strip & lines, return clean text."""
        path = self.data_dir / rel_path
        if not path.exists():
            logger.debug("[RawProfileReader] Not found: %s", path)
            return ""
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
            cleaned = [l for l in lines if not l.startswith("&")]
            return "\n".join(cleaned).strip()
        except Exception as exc:
            logger.warning("[RawProfileReader] Could not read %s: %s", path, exc)
            return ""

    @staticmethod
    def _section(title: str, content: str) -> str:
        bar = "─" * 60
        return f"{bar}\n## {title}\n{bar}\n{content}"
