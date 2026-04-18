"""
LaTeX renderer for CVs.

Generates a .tex source file from the CV data dict, then optionally compiles
it to PDF with pdflatex (if installed).

Design goals:
- Visually matches cv_template.html: dark navy sidebar, two-column A4
- Header is a full-width colored box (not just lines)
- Programming skills have visual fill bars (matches HTML skill bars)
- Sidebar has ~10pt left padding, main column has ~14pt left padding

Required LaTeX packages (all standard in TeX Live / MiKTeX):
  geometry, xcolor, paracol, fontenc, inputenc, lmodern,
  enumitem, hyperref, microtype, needspace, fancyhdr,
  eso-pic, tcolorbox, calc

Optional (degrades gracefully if missing):
  fontawesome5  (icons next to contact fields)

To compile:
  pdflatex cv.tex
  (run twice for correct layout)
"""

import logging
import subprocess
from pathlib import Path

from config import CVS_DIR

logger = logging.getLogger("latex_renderer")

# Skill level heuristic — same values as html_renderer for consistency
_SKILL_LEVELS = {
    "python": 90, "javascript": 60, "js": 60, "c++": 35, "cpp": 35,
    "sql": 75, "html": 70, "css": 65, "xml": 80,
    "go": 25, "matlab": 40, "rapid": 35, "excel": 50, "arduino": 65,
}


def _skill_level(name: str) -> int:
    low = name.lower()
    if low in _SKILL_LEVELS:
        return _SKILL_LEVELS[low]
    if "/" in low:
        first = low.split("/")[0]
        if first in _SKILL_LEVELS:
            return _SKILL_LEVELS[first]
    return 60


# ── LaTeX special-character escaping ─────────────────────────────────────────

_ESCAPE_MAP = [
    ("\\", r"\textbackslash{}"),  # must be first
    ("&",  r"\&"),
    ("%",  r"\%"),
    ("$",  r"\$"),
    ("#",  r"\#"),
    ("_",  r"\_"),
    ("{",  r"\{"),
    ("}",  r"\}"),
    ("~",  r"\textasciitilde{}"),
    ("^",  r"\textasciicircum{}"),
    ("<",  r"\textless{}"),
    (">",  r"\textgreater{}"),
]


def _tex(text: str) -> str:
    """Escape a plain-text string for safe use in LaTeX."""
    if not text:
        return ""
    out = str(text)
    out = out.replace("\\", r"\textbackslash{}")
    for char, replacement in _ESCAPE_MAP[1:]:
        out = out.replace(char, replacement)
    return out


def _url(text: str) -> str:
    """Wrap a URL in \\url{} after minimal escaping."""
    if not text:
        return ""
    safe = text.replace("%", r"\%").replace("#", r"\#")
    return rf"\url{{{safe}}}"


# ── Renderer class ────────────────────────────────────────────────────────────

class LaTeXRenderer:
    """Renders CV JSON dicts to a .tex file and optionally compiles to PDF."""

    def __init__(self, output_dir: Path = CVS_DIR):
        self.output_dir = output_dir

    def render(
        self,
        cv_data: dict,
        folder_name: str,
        contact: dict | None = None,
    ) -> Path:
        folder = self.output_dir / folder_name
        folder.mkdir(parents=True, exist_ok=True)

        cv = dict(cv_data)
        if contact:
            cv["contact"] = {k: v for k, v in contact.items() if k != "name"}
            if contact.get("name"):
                cv["name"] = contact["name"]

        tex_content = self._build_document(cv)
        tex_path = folder / "cv.tex"
        tex_path.write_text(tex_content, encoding="utf-8")
        logger.info("[LaTeX] Saved: %s", tex_path)

        compiled = self._compile(tex_path)
        if compiled:
            print(f"  [LaTeX] PDF compiled → {folder / 'cv.pdf'}")
        else:
            print(f"  [LaTeX] .tex saved -> {tex_path.name}  (compile: pdflatex {tex_path.name})")

        return folder

    # ── Document builder ──────────────────────────────────────────────────────

    def _build_document(self, cv: dict) -> str:
        name       = cv.get("name", "")
        tagline    = cv.get("tagline", "")
        summary    = cv.get("summary", "")
        exp        = cv.get("experience", [])
        projects   = cv.get("projects", [])
        edu        = cv.get("education", [])
        skills     = cv.get("skills", {})
        langs      = cv.get("languages", [])
        certs      = cv.get("certifications", [])
        contact    = cv.get("contact", {})
        strengths  = cv.get("personal_strengths", [])
        role_focus = cv.get("role_focus") or cv.get("category_focus") or cv.get("group_focus", "")
        category   = cv.get("_category", "")

        # Extract github nickname for header (from contact data merged above)
        github_nick = ""
        if contact.get("github"):
            github_val = contact["github"].strip().rstrip("/")
            if "github.com" in github_val:
                github_nick = github_val.split("github.com/")[-1].split("/")[0]
            else:
                github_nick = github_val

        parts = [
            self._preamble(),
            r"\begin{document}",
            r"",
            self._background_sidebar(),
            r"% Column setup — must be before \begin{paracol}",
            r"\setlength{\columnsep}{0pt}",
            r"\columnratio{0.305}",
            r"\begin{paracol}{2}",
            r"",
            r"% ─── SIDEBAR ────────────────────────────────────────────────────────",
            r"{\color{SidebarText}\raggedright",
            r"\setlength{\leftskip}{10pt}",
            r"\setlength{\rightskip}{8pt}",
            r"\addtolength{\linewidth}{-18pt}",
            r"\vspace*{36pt}",
            r"",
        ]

        # Sidebar — contact
        if contact:
            parts += self._sidebar_contact(contact)

        # Sidebar — programming with skill bars
        prog = skills.get("programming", [])
        if prog:
            parts += [r"\sidebarSection{Programming}"]
            for lang in prog:
                level = _skill_level(lang) / 100.0
                parts.append(rf"\skillbar{{{_tex(lang)}}}{{{level:.2f}}}")
            parts.append(r"")

        # Sidebar — languages (moved up, before certifications and frameworks)
        if langs:
            parts += [r"\sidebarSection{Languages}"]
            for lang in langs:
                lvl = lang.get("level", "")
                parts.append(
                    rf"{{\fontsize{{8pt}}{{10pt}}\selectfont {_tex(lang.get('language', ''))}}}\ "
                    rf"\textcolor{{Accent}}{{\fontsize{{7pt}}{{9pt}}\selectfont {_tex(lvl)}}}\\[3pt]"
                )
            parts.append(r"")

        # Sidebar — certifications (between languages and frameworks)
        if certs:
            parts += [r"\sidebarSection{Certifications}"]
            for c in certs:
                parts.append(rf"{{\fontsize{{7.5pt}}{{9.5pt}}\selectfont {_tex(c)}}}\\[2pt]")
            parts.append(r"")

        # Sidebar — frameworks
        fw = skills.get("frameworks", [])
        if fw:
            parts += [r"\sidebarSection{Frameworks \& Libraries}"]
            for f in fw:
                parts.append(rf"{{\fontsize{{7.5pt}}{{9.5pt}}\selectfont {_tex(f)}}}\\[2pt]")
            parts.append(r"")

        # Sidebar — tools
        tools = skills.get("tools", [])
        if tools:
            parts += [r"\sidebarSection{Tools \& Infra}"]
            for t in tools:
                parts.append(rf"{{\fontsize{{7.5pt}}{{9.5pt}}\selectfont {_tex(t)}}}\\[2pt]")
            parts.append(r"")

        # Sidebar — databases
        dbs = skills.get("databases", [])
        if dbs:
            parts += [r"\sidebarSection{Databases}"]
            for d in dbs:
                parts.append(rf"{{\fontsize{{7.5pt}}{{9.5pt}}\selectfont {_tex(d)}}}\\[2pt]")
            parts.append(r"")

        # Sidebar — domains
        domains = skills.get("domains", [])
        if domains:
            parts += [r"\sidebarSection{Domains}"]
            for d in domains:
                parts.append(rf"{{\fontsize{{7.5pt}}{{9.5pt}}\selectfont {_tex(d)}}}\\[2pt]")
            parts.append(r"")

        # Sidebar — strengths (needspace keeps the heading + all items on the same page)
        if strengths:
            n = len(strengths)
            parts += [rf"\needspace{{{n + 2}\baselineskip}}", r"\sidebarSection{Strengths}"]
            for s in strengths:
                parts.append(rf"{{\fontsize{{7.5pt}}{{9.5pt}}\selectfont {_tex(s)}}}\\[2pt]")
            parts.append(r"")

        parts += [
            r"}",  # end sidebar group (restores leftskip/rightskip/linewidth)
            r"",
            r"\switchcolumn",
            r"",
            r"% ─── MAIN COLUMN ────────────────────────────────────────────────────",
        ]

        # Header — full column width (no indent group yet)
        parts += self._header_block(name, tagline, category, github_nick)

        # Main column content with left/right padding (mirrors HTML .main padding)
        parts += [
            r"\begingroup",
            r"\setlength{\leftskip}{14pt}",
            r"\setlength{\rightskip}{12pt}",
            r"\addtolength{\linewidth}{-26pt}",
            r"",
        ]

        if summary:
            parts += [
                r"\cvSection{Profile}",
                rf"{{\small {_tex(summary)}}}",
                r"",
            ]

        if role_focus:
            label = "Why This Category" if category else "Why This Role"
            parts += [
                rf"\cvSection{{{_tex(label)}}}",
                rf"{{\small {_tex(role_focus)}}}",
                r"",
            ]

        if exp:
            parts += [r"\cvSection{Experience}"]
            for job in exp:
                parts += self._experience_item(job)
            parts.append(r"")

        if projects:
            parts += [r"\cvSection{Projects}"]
            for proj in projects:
                parts += self._project_item(proj)
            parts.append(r"")

        if edu:
            parts += [r"\cvSection{Education}"]
            if len(edu) >= 3:
                parts += self._education_grid(edu)
            else:
                for e in edu:
                    parts += self._education_item(e)
            parts.append(r"")

        parts += [
            r"\endgroup",
            r"",
            r"\end{paracol}",
            r"\end{document}",
        ]

        return "\n".join(parts)

    # ── Section builders ──────────────────────────────────────────────────────

    def _sidebar_contact(self, contact: dict) -> list[str]:
        lines = [r"\sidebarSection{Contact}"]
        icon_map = {
            "email":    r"\faEnvelope",
            "phone":    r"\faPhone",
            "linkedin": r"\faLinkedin",
            "github":   r"\faGithub",
            "location": r"\faMapMarker*",
        }
        for key, val in contact.items():
            icon = icon_map.get(key, r"\faCircle")
            if key in ("linkedin", "github"):
                lines.append(
                    rf"  {icon}\ \href{{{val}}}{{"
                    rf"\textcolor{{Accent}}{{\fontsize{{8pt}}{{10pt}}\selectfont {_tex(val)}}}}}\\[3pt]"
                )
            elif key == "email":
                lines.append(
                    rf"  {icon}\ \href{{mailto:{val}}}{{"
                    rf"\textcolor{{Accent}}{{\fontsize{{8pt}}{{10pt}}\selectfont {_tex(val)}}}}}\\[3pt]"
                )
            else:
                lines.append(
                    rf"  {icon}\ {{\fontsize{{8pt}}{{10pt}}\selectfont {_tex(val)}}}\\[3pt]"
                )
        lines.append(r"")
        return lines

    def _header_block(self, name: str, tagline: str, category: str, github_nick: str = "") -> list[str]:
        """
        Colored header box — matches HTML .header (dark navy background, white text).
        github_nick shown only when provided (from contact data at render time).
        """
        lines = [
            r"\begin{tcolorbox}[",
            r"  colback=SidebarBg, colframe=SidebarBg,",
            r"  arc=0mm, boxrule=0pt,",
            r"  left=16pt, right=14pt, top=11pt, bottom=11pt,",
            r"  before skip=0pt, after skip=10pt,",
            r"]",
        ]
        if name:
            lines.append(
                rf"{{\fontsize{{18pt}}{{22pt}}\selectfont\bfseries\color{{white}}"
                rf"\MakeUppercase{{{_tex(name)}}}}}"
            )
        # GitHub nickname — only shown when contact provides a github username
        if github_nick:
            lines.append(
                rf"\\[2pt]{{\fontsize{{7pt}}{{9pt}}\selectfont\color{{NickColor}}"
                rf"\texttt{{github: {_tex(github_nick)}}}}}"
            )
        if tagline:
            lines.append(
                rf"\\[3pt]{{\fontsize{{8.5pt}}{{11pt}}\selectfont\color{{TaglineColor}}{_tex(tagline)}}}"
            )
        if category:
            lines.append(
                rf"\\[2pt]{{\fontsize{{8pt}}{{10pt}}\selectfont\color{{MutedText!70!white}}\textit{{{_tex(category)}}}}}"
            )
        lines += [r"\end{tcolorbox}", r""]
        return lines

    def _experience_item(self, job: dict) -> list[str]:
        title      = _tex(job.get("title", ""))
        company    = _tex(job.get("company", ""))
        period     = _tex(job.get("period", ""))
        loc        = _tex(job.get("location", ""))
        desc       = _tex(job.get("description", ""))
        highlights = job.get("highlights", [])
        techs      = job.get("technologies", [])

        lines = [
            r"\needspace{5\baselineskip}",
            r"\vspace{4pt}",
            # Title + period badge on same line
            rf"{{\small\bfseries\color{{MainTitle}}{title}}}"
            rf"\hfill{{\setlength{{\fboxsep}}{{2pt}}\colorbox{{SidebarBg}}{{"
            rf"\color{{white}}\fontsize{{7.5pt}}{{9pt}}\selectfont\ {period}\ }}}}\\[-1pt]",
        ]
        if company or loc:
            sub = company
            if loc:
                sub += rf"\ \textbullet\ {loc}"
            lines.append(
                rf"{{\fontsize{{8.5pt}}{{11pt}}\selectfont\color{{SubText}} {sub}}}\\[2pt]"
            )
        if desc:
            lines.append(rf"{{\small {desc}}}\\[2pt]")
        if highlights:
            lines.append(
                r"\begin{itemize}["
                r"leftmargin=10pt,itemsep=1pt,topsep=0pt,"
                r"label={\small\color{SidebarBg}$\triangleright$}"
                r"]"
            )
            for h in highlights:
                lines.append(rf"  \item {{\small {_tex(h)}}}")
            lines.append(r"\end{itemize}")
        if techs:
            tech_str = ", ".join(_tex(t) for t in techs)
            lines.append(
                rf"{{\fontsize{{7.5pt}}{{9pt}}\selectfont\color{{MutedText}} {tech_str}}}\\[2pt]"
            )
        lines.append(r"")
        return lines

    def _project_item(self, proj: dict) -> list[str]:
        """All projects use the same style — JSON order is the only priority signal."""
        title  = _tex(proj.get("title", ""))
        period = _tex(proj.get("period", ""))
        desc   = _tex(proj.get("description", ""))
        techs  = proj.get("technologies", [])

        lines = [
            r"\needspace{3\baselineskip}",
            r"\vspace{3pt}",
            rf"{{\small\bfseries\color{{MainTitle}} {title}}}",
        ]
        if period:
            lines[-1] += rf"\ {{\fontsize{{8pt}}{{10pt}}\selectfont\color{{MutedText}} {period}}}"
        lines[-1] += r"\\"
        if desc:
            lines.append(rf"{{\small {desc}}}\\[1pt]")
        if techs:
            tech_str = ", ".join(_tex(t) for t in techs)
            lines.append(
                rf"{{\fontsize{{7.5pt}}{{9pt}}\selectfont\color{{MutedText}} {tech_str}}}\\[2pt]"
            )
        lines.append(r"")
        return lines

    def _education_grid(self, edu_list: list) -> list[str]:
        """Render education entries in a 2-column grid to save vertical space."""
        lines = [r"\begin{tabular}{@{}p{0.48\linewidth}@{\hspace{0.04\linewidth}}p{0.48\linewidth}@{}}"]
        pairs = [edu_list[i:i+2] for i in range(0, len(edu_list), 2)]
        for pair in pairs:
            cells = []
            for edu in pair:
                degree = _tex(edu.get("degree", ""))
                field  = _tex(edu.get("field", ""))
                inst   = _tex(edu.get("institution", ""))
                period = _tex(edu.get("period", ""))
                note   = _tex(edu.get("note", ""))
                cell = rf"{{\small\bfseries {degree}}}"
                if field:
                    cell += rf"\ {{\small\color{{SubText}} {field}}}"
                cell += r"\newline "
                if inst:
                    cell += rf"{{\small {inst}}}\newline "
                if period:
                    cell += rf"{{\footnotesize\color{{MutedText}} {period}}}"
                cells.append(cell)
            # Pad to 2 cells if odd number
            while len(cells) < 2:
                cells.append("")
            lines.append(f"  {cells[0]} & {cells[1]} \\\\[4pt]")
        lines.append(r"\end{tabular}")
        return lines

    def _education_item(self, edu: dict) -> list[str]:
        degree = _tex(edu.get("degree", ""))
        field  = _tex(edu.get("field", ""))
        inst   = _tex(edu.get("institution", ""))
        period = _tex(edu.get("period", ""))
        note   = _tex(edu.get("note", ""))

        lines = [r"\vspace{3pt}"]
        degree_line = rf"{{\small\bfseries {degree}}}"
        if field:
            degree_line += rf"\ {{\small\color{{SubText}} {field}}}"
        lines.append(degree_line + r"\\")
        if inst:
            lines.append(rf"{{\small {inst}}}\\")
        if period:
            lines.append(
                rf"{{\fontsize{{8pt}}{{10pt}}\selectfont\color{{MutedText}} {period}}}\\[3pt]"
            )
        return lines

    # ── Preamble ──────────────────────────────────────────────────────────────

    @staticmethod
    def _preamble() -> str:
        return r"""% ══════════════════════════════════════════════════════════════════════════════
% CV generated by CV Maker  —  https://github.com/kilogrampaliwa/cv-maker
% ──────────────────────────────────────────────────────────────────────────────
% EASY MODIFICATIONS:
%   Colors    → search for \definecolor
%   Layout    → change \columnratio (sidebar width ratio)
%   Footer    → edit \fancyfoot below
%   Spacing   → change \vspace and \setlength values
%
% To compile:
%   pdflatex cv.tex   (run twice for correct column heights)
% ══════════════════════════════════════════════════════════════════════════════

\documentclass[10pt,a4paper]{article}

% ─── PACKAGES ─────────────────────────────────────────────────────────────────
\usepackage[a4paper, top=8mm, bottom=10mm, left=0mm, right=0mm]{geometry}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{helvet}              % Helvetica — matches HTML Arial/sans-serif stack
\renewcommand{\familydefault}{\sfdefault}
\usepackage{microtype}
\usepackage{xcolor}
\usepackage{paracol}
\usepackage{eso-pic}
\usepackage{enumitem}
\usepackage{hyperref}
\usepackage{needspace}
\usepackage{fancyhdr}
\usepackage{tcolorbox}      % header colored box
\usepackage{calc}           % arithmetic on lengths (used by \skillbar)
% Optional — comment out if fontawesome5 is not installed
\usepackage{fontawesome5}

\hypersetup{hidelinks, pdfencoding=auto}
\setlength{\parindent}{0pt}
\setlength{\parskip}{0pt}
\setlength{\fboxsep}{0pt}

% ─── FOOTER ───────────────────────────────────────────────────────────────────
\pagestyle{fancy}
\fancyhf{}
\renewcommand{\headrulewidth}{0pt}
\fancyfoot[C]{\fontsize{7pt}{9pt}\selectfont\color{MutedText}%
  Generated with kilogrampaliwa\textquoteright s CV Maker%
  \quad\textperiodcentered\quad\thepage\ /\ \pageref{LastPage}}

% ─── COLORS ───────────────────────────────────────────────────────────────────
% Change hex values here to restyle the whole CV instantly.
\definecolor{SidebarBg}{HTML}{2D325A}    % dark navy — sidebar + header background
\definecolor{SidebarText}{HTML}{F0F0F0}  % light grey — sidebar body text
\definecolor{Accent}{HTML}{A8B4E8}       % light blue — sidebar headings + skill bars
\definecolor{NickColor}{HTML}{9299B7}    % muted blue — nickname below real name
\definecolor{TaglineColor}{HTML}{C8CFE8} % lighter blue — tagline in header
\definecolor{MainTitle}{HTML}{2D325A}    % section titles and job titles
\definecolor{SubText}{HTML}{5A6D9C}      % company name, field of study
\definecolor{MutedText}{HTML}{888888}    % dates, tech tags, footnotes
\definecolor{BodyText}{HTML}{2D2D2D}     % main body text

\color{BodyText}

% ─── CUSTOM MACROS ────────────────────────────────────────────────────────────

% Main column section heading — matches .section-title in HTML
\newcommand{\cvSection}[1]{%
  \vspace{6pt}%
  {\fontsize{9pt}{11pt}\selectfont\bfseries\color{MainTitle}\MakeUppercase{#1}}\\[-4pt]%
  {\color{MainTitle}\rule{\linewidth}{1.5pt}}\\[4pt]%
}

% Sidebar section heading — matches .sidebar h2 in HTML
\newcommand{\sidebarSection}[1]{%
  \vspace{8pt}%
  {\fontsize{7pt}{9pt}\selectfont\bfseries\color{Accent}\MakeUppercase{#1}}\\[-3pt]%
  {\color{Accent!25!SidebarBg}\rule{\linewidth}{0.4pt}}\\[4pt]%
}

% Skill bar — matches .skill-bar-bg / .skill-bar-fill in HTML
% Usage: \skillbar{Python}{0.90}
% Uses a scratch length to compute fill width via the calc package.
\newlength{\skillfillen}
\newcommand{\skillbar}[2]{%
  \setlength{\skillfillen}{\linewidth * \real{#2}}%
  {\fontsize{8pt}{10pt}\selectfont #1}\\[1.5pt]%
  {\color{SidebarText!15!SidebarBg}\rule{\linewidth}{3.5pt}}%
  \hspace{-\linewidth}%
  {\color{Accent}\rule{\skillfillen}{3.5pt}}\\[4pt]%
}

% LastPage label for footer page count
\usepackage{lastpage}"""

    @staticmethod
    def _background_sidebar() -> str:
        return r"""% ─── SIDEBAR BACKGROUND (repeats on every page via eso-pic) ──────────────────
% To change sidebar width: update both this \rule width AND \columnratio below.
\AddToShipoutPictureBG{%
  \AtPageLowerLeft{%
    \color{SidebarBg}\rule{64mm}{\paperheight}%
  }%
}

"""

    # ── Compilation ───────────────────────────────────────────────────────────

    @staticmethod
    def _compile(tex_path: Path) -> bool:
        """Compile with pdflatex (twice for correct layout). Returns True on success."""
        try:
            kwargs = {
                "cwd": str(tex_path.parent),
                "timeout": 60,
                "capture_output": True,
                "text": True,
            }
            for _ in range(2):
                result = subprocess.run(
                    ["pdflatex", "-interaction=nonstopmode", tex_path.name],
                    **kwargs,
                )
            if result.returncode == 0:
                logger.info("[LaTeX] pdflatex compile succeeded: %s", tex_path)
                return True
            logger.warning(
                "[LaTeX] pdflatex returned %d\nStdout: %s",
                result.returncode, result.stdout[-800:],
            )
            return False
        except FileNotFoundError:
            logger.debug("[LaTeX] pdflatex not found — skipping compile")
            return False
        except subprocess.TimeoutExpired:
            logger.warning("[LaTeX] pdflatex timed out for %s", tex_path)
            return False
        except Exception as exc:
            logger.warning("[LaTeX] pdflatex error: %s", exc)
            return False
