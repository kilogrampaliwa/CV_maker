"""
User profile loader.

Reads all .md files from user_data_folders/ and the old LaTeX CV,
builds a structured dict representing the candidate's full profile.

Per initial_prompt.md:
- All CV data MUST be based on user experience — no hallucination.
- Per using_llm_rules.md: do NOT use PII (name, age) for search unless HITL approves.
"""

import logging
import re
from pathlib import Path

from config import USER_DATA_DIR, ROOT_DIR
import json

logger = logging.getLogger("main")


class ProfileLoader:
    """Loads and structures user profile from markdown files."""

    def __init__(self, user_data_dir: Path = USER_DATA_DIR):
        self.user_data_dir = user_data_dir
        self._profile: dict = {}

    # ── Public ────────────────────────────────────────────────────────────────

    def load(self) -> dict:
        """
        Load all user data files and return a structured profile dict.
        Lines starting with & are ignored (per initial_prompt.md convention).
        """
        self._profile = {
            "programming_languages": self._load_programming_languages(),
            "technologies": self._load_technologies(),
            "other_tech_abilities": self._load_other_tech(),
            "personal_abilities": self._load_personal(),
            "education": self._load_education(),
            "work_experience": self._load_work_experience(),
            "roles_aspired": self._load_roles_aspired(),
            "whoami": self._load_whoami(),
            "old_cv_text": self._load_old_cv(),
            "skills_flat": [],
        }
        self._profile["skills_flat"] = self._build_skills_flat()
        logger.info("Profile loaded. Skills flat list has %d entries.", len(self._profile["skills_flat"]))
        return self._profile

    def get_profile(self) -> dict:
        if not self._profile:
            return self.load()
        return self._profile

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _read_md(path: Path) -> str:
        """Read .md file, strip lines starting with & (metadata/comments)."""
        if not path.exists():
            return ""
        lines = path.read_text(encoding="utf-8").splitlines()
        return "\n".join(l for l in lines if not l.startswith("&"))

    @staticmethod
    def _extract_bullets(text: str) -> list[str]:
        """Extract lines starting with * or - as bullet items."""
        bullets = []
        for line in text.splitlines():
            m = re.match(r"^\s*[*\-]\s+(.+)", line)
            if m:
                bullets.append(m.group(1).strip())
        return bullets

    @staticmethod
    def _extract_sections(text: str) -> dict[str, str]:
        """Split markdown by ## headings into a dict {heading: content}."""
        sections: dict[str, str] = {}
        current = "__top__"
        buf: list[str] = []
        for line in text.splitlines():
            if line.startswith("## ") or line.startswith("### "):
                sections[current] = "\n".join(buf).strip()
                current = line.lstrip("#").strip()
                buf = []
            else:
                buf.append(line)
        sections[current] = "\n".join(buf).strip()
        return sections

    # ── Loaders ───────────────────────────────────────────────────────────────

    def _load_programming_languages(self) -> dict[str, str]:
        path = self.user_data_dir / "abilities" / "input" / "programing_languages.md"
        text = self._read_md(path)
        sections = self._extract_sections(text)
        result = {}
        for lang, content in sections.items():
            if lang == "__top__":
                continue
            bullets = self._extract_bullets(content)
            result[lang] = bullets
        return result

    def _load_technologies(self) -> dict[str, str]:
        path = self.user_data_dir / "abilities" / "input" / "known_technologies.md"
        text = self._read_md(path)
        sections = self._extract_sections(text)
        return {k: self._extract_bullets(v) for k, v in sections.items() if k != "__top__"}

    def _load_other_tech(self) -> list[str]:
        path = self.user_data_dir / "abilities" / "input" / "other_technological_ablities.md"
        text = self._read_md(path)
        sections = self._extract_sections(text)
        tools = list(sections.keys())
        return [t for t in tools if t not in ("__top__",)]

    def _load_personal(self) -> dict[str, list[str]]:
        path = self.user_data_dir / "abilities" / "input" / "personal_abilities.md"
        text = self._read_md(path)
        sections = self._extract_sections(text)
        result = {}
        for heading, content in sections.items():
            if heading == "__top__":
                continue
            result[heading] = self._extract_bullets(content)
        return result

    def _load_education(self) -> str:
        path = self.user_data_dir / "education" / "input" / "education.md"
        return self._read_md(path)

    def _load_work_experience(self) -> str:
        path = self.user_data_dir / "work_experience" / "input" / "work_experience.md"
        return self._read_md(path)

    def _load_roles_aspired(self) -> list[str]:
        path = self.user_data_dir / "roles_aspired" / "input" / "roles_i_would_like.md"
        text = self._read_md(path)
        sections = self._extract_sections(text)
        return [k for k in sections if k not in ("__top__", "Roles I'm looking for")]

    def _load_whoami(self) -> str:
        path = self.user_data_dir / "whoami.md"
        return self._read_md(path)

    def _load_old_cv(self) -> str:
        path = self.user_data_dir / "old_cv" / "old_cv_from_latex.txt"
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8")

    def _build_skills_flat(self) -> list[str]:
        """
        Build a flat, deduplicated list of all skills/tools for matching.
        Used by the offer filter to score match %.
        """
        skills: set[str] = set()

        for lang in self._profile.get("programming_languages", {}):
            skills.add(lang.lower())

        for tech in self._profile.get("technologies", {}):
            skills.add(tech.lower())

        for tool in self._profile.get("other_tech_abilities", []):
            skills.add(tool.lower())

        # Add known aliases / common name variants
        _aliases = {
            "python": ["python", "py"],
            "javascript": ["javascript", "js"],
            "c++": ["c++", "cpp"],
            "sql": ["sql", "postgresql", "mysql", "postgres"],
            "pandas": ["pandas"],
            "django": ["django"],
            "react": ["react", "reactjs"],
            "git": ["git", "bitbucket", "github"],
            "xml": ["xml", "lxml"],
            "html": ["html", "html/css", "css"],
            "json": ["json"],
            "docker": [],
            "llm": ["llm", "llms", "openai", "anthropic", "claude", "gpt", "langchain"],
            "api": ["api", "fastapi", "rest", "restful"],
        }
        for canonical, variants in _aliases.items():
            if canonical in skills or any(v in skills for v in variants):
                for v in variants:
                    skills.add(v)

        return sorted(skills)

    def to_prompt_text(self) -> str:
        """
        Render the profile as a clean text block suitable for LLM system prompt.
        If enriched_profile.json exists, uses that as the primary source (richer data).
        Falls back to raw .md file data otherwise.
        Does NOT include name/personal identifiers (anonymous by default per rules).
        """
        enriched_path = USER_DATA_DIR / "enriched_profile.json"
        if enriched_path.exists():
            return self._enriched_to_text(enriched_path)
        return self._raw_to_text()

    def to_cv_writer_prompt(self) -> str:
        """
        Full source dump for CV generation — includes enriched profile + projects + old CV text.
        Passes everything the LLM needs to WRITE (not just format) a new CV.
        """
        enriched_path = USER_DATA_DIR / "enriched_profile.json"
        sections = []

        if enriched_path.exists():
            sections.append(self._enriched_to_text(enriched_path))
        else:
            sections.append(self._raw_to_text())

        # Add projects extracted from old CV (not present in enriched_profile.json)
        projects_text = self._extract_projects_from_old_cv()
        if projects_text:
            sections.append("\n## Academic & Personal Projects (from original CV)\n" + projects_text)

        # Add raw old CV text as reference for original descriptions
        old_cv = self._profile.get("old_cv_text", "") if self._profile else ""
        if not old_cv:
            old_cv_path = ROOT_DIR / "user_data_folders" / "old_cv" / "old_cv_from_latex.txt"
            if old_cv_path.exists():
                old_cv = old_cv_path.read_text(encoding="utf-8")
        if old_cv:
            marker = "% EDIT AFTER THIS POINT"
            idx = old_cv.find(marker)
            relevant = old_cv[idx:] if idx >= 0 else old_cv
            # Only include the content (career target + work experience + projects text blocks)
            sections.append(
                "\n## Original CV Text (source material — REWRITE this, don't copy)\n"
                + relevant[:6000]
            )

        return "\n\n---\n\n".join(sections)

    def _extract_projects_from_old_cv(self) -> str:
        """Extract the Projects section text from the old LaTeX CV."""
        old_cv_path = ROOT_DIR / "user_data_folders" / "old_cv" / "old_cv_from_latex.txt"
        if not old_cv_path.exists():
            return ""
        text = old_cv_path.read_text(encoding="utf-8")
        # Find the Projects cvsection
        start = text.find("\\cvsection{Projects}")
        if start < 0:
            start = text.find("Projects}")
        if start < 0:
            return ""
        # Extract up to next major section or end
        chunk = text[start:start + 3000]
        return chunk

    def _enriched_to_text(self, enriched_path) -> str:
        """Render the enriched_profile.json into a clean prompt-ready text."""
        ep = json.loads(enriched_path.read_text(encoding="utf-8"))
        lines = ["# Candidate Profile (enriched)\n"]

        lines.append(f"## Professional Summary\n{ep.get('professional_summary', '')}")
        lines.append(f"\n## Career Target\n{ep.get('career_target', '')}")

        lines.append("\n## Work Experience")
        for exp in ep.get("work_experience", []):
            lines.append(f"\n### {exp.get('title')} @ {exp.get('company')} ({exp.get('period')})")
            if exp.get("description"):
                lines.append(exp["description"])
            for h in exp.get("highlights", []):
                lines.append(f"* {h}")
            techs = exp.get("technologies", [])
            if techs:
                lines.append(f"Tech: {', '.join(techs)}")

        lines.append("\n## Education")
        for edu in ep.get("education", []):
            lines.append(f"- {edu.get('degree')} {edu.get('field')} — {edu.get('institution')}"
                         + (f" ({edu.get('note')})" if edu.get("note") else ""))

        skills = ep.get("skills", {})
        lines.append("\n## Programming Languages")
        for lang in skills.get("programming_languages", []):
            lines.append(f"- {lang['name']}: {lang.get('level','')} ({lang.get('years','')} yrs)")

        lines.append("\n## Frameworks & Libraries")
        for fw in skills.get("frameworks", []):
            lines.append(f"- {fw}")

        lines.append("\n## Tools")
        for tool in skills.get("tools", []):
            lines.append(f"- {tool}")

        lines.append("\n## Databases")
        for db in skills.get("databases", []):
            lines.append(f"- {db}")

        lines.append("\n## Domains")
        for d in skills.get("domains", []):
            lines.append(f"- {d}")

        lines.append("\n## Languages")
        for lang in ep.get("languages", []):
            lines.append(f"- {lang['language']}: {lang.get('level','')} — {lang.get('note','')}")

        certs = ep.get("certifications", [])
        if certs:
            lines.append("\n## Certifications")
            for c in certs:
                lines.append(f"- {c}")

        lines.append("\n## Key Strengths")
        for s in ep.get("key_strengths", []):
            lines.append(f"- {s}")

        lines.append(f"\n## Career Note\n{ep.get('career_note', '')}")

        return "\n".join(lines)

    def _raw_to_text(self) -> str:
        """Fallback: render from raw .md files (used before enrich-profile is run)."""
        p = self.get_profile()
        lines = ["# Candidate Profile\n"]

        lines.append("## Programming Languages")
        for lang, bullets in p.get("programming_languages", {}).items():
            lines.append(f"- {lang}: {'; '.join(bullets[:2]) if bullets else 'known'}")

        lines.append("\n## Technologies & Frameworks")
        for tech in p.get("technologies", {}):
            lines.append(f"- {tech}")

        lines.append("\n## Other Technical Tools")
        for tool in p.get("other_tech_abilities", []):
            lines.append(f"- {tool}")

        lines.append("\n## Soft Skills / Personal")
        for trait, bullets in p.get("personal_abilities", {}).items():
            lines.append(f"- {trait}: {'; '.join(bullets[:2]) if bullets else ''}")

        lines.append("\n## Roles Aspired")
        for role in p.get("roles_aspired", []):
            lines.append(f"- {role}")

        lines.append("\n## Education")
        lines.append(p.get("education", "See old CV"))

        lines.append("\n## Work Experience")
        lines.append(p.get("work_experience", "See old CV"))

        lines.append("\n## Old CV Reference (LaTeX source)")
        old_cv = p.get("old_cv_text", "")
        if old_cv:
            marker = "% EDIT AFTER THIS POINT"
            idx = old_cv.find(marker)
            lines.append(old_cv[idx:] if idx >= 0 else old_cv[:3000])

        return "\n".join(lines)
