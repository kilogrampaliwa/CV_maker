# CV Maker

An LLM-powered CV generator that reads your raw career notes and produces
polished, tailored CVs for multiple job categories — without hallucinating
facts about you.

You fill in plain Markdown files describing your experience and skills. The
tool interprets them, runs an accuracy verifier, and outputs a complete CV
set as HTML, LaTeX, and PDF.

---

## How it works

```
user_data_folders/*.md   (your raw notes — casual language, typos OK)
        │
        ▼
  [LLM] Universal CV writer
        │   Interprets notes → writes professional descriptions
        │   Verifier cross-checks output against your notes
        │
        ▼
  [LLM] Standards check (per category)
        │   Researches what hiring managers look for in 2025
        │
        ▼
  [LLM] Category CV writer × N categories
        │   Rewrites Universal CV to match each job type
        │
        ▼
  Renderer → cv_data.json + cv.html + cv.tex + cv.pdf
```

**Privacy:** your name, email, and phone are never stored in the database.
They are asked once at the very end and written only into the rendered output files.

---

## Before you start — checklist

Work through this once before running anything.

### 1. Python 3.10+

```bash
python --version   # must be 3.10 or newer
```

### 2. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 3. Get an OpenRouter API key

The tool calls LLMs via [OpenRouter](https://openrouter.ai/) — a single API that
routes to Gemini, Claude, and others.

1. Create a free account at [openrouter.ai](https://openrouter.ai/)
2. Go to **Keys** and generate a key
3. Add credit — one full CV generation run typically costs **$0.05–$0.20**
   depending on which models fire (Gemini Flash is cheapest, Claude Opus is the
   fallback)

Copy the example file and paste your key:

```bash
cp api_keys/keys.json.example api_keys/keys.json
```

Open `api_keys/keys.json` and replace `sk-or-v1-YOUR_KEY_HERE` with your key.
This file is git-ignored — it will never be committed.

### 4. Install optional renderers (for PDF output)

**HTML → PDF** via headless Chrome (recommended):
```bash
pip install playwright
playwright install chromium
```

**LaTeX → PDF** (alternative — gives a `.tex` file you can edit too):
```bash
# Windows: download and install MiKTeX from https://miktex.org/
# Linux:   sudo apt install texlive-latex-base texlive-fonts-recommended
# macOS:   brew install --cask mactex
```

You can skip both and open `cv.html` in a browser and use **File → Print → Save as PDF** instead.

### 5. Fill in your profile

Open each file in `user_data_folders/` and replace the example content with your
own. Write naturally — typos, fragments, and informal language are fine.
The LLM rewrites everything professionally; it does not copy your words.

**Required — the pipeline will produce a poor CV without these:**

| File | What to write |
|------|---------------|
| `whoami.md` | Brief description of who you are, or paste old CV text |
| `roles_aspired/input/roles_i_would_like.md` | Job types you are targeting |
| `work_experience/input/work_experience.md` | All jobs, reverse-chronological |
| `abilities/input/programing_languages.md` | Programming languages you know |
| `abilities/input/known_technologies.md` | Frameworks, libraries, tools |
| `education/input/education.md` | Degrees, reverse-chronological, with years |

**Recommended — improves output quality:**

| File | What to write |
|------|---------------|
| `projects/input/academics.md` | Thesis and university projects |
| `projects/input/educational.md` | Hobby and learning projects |
| `projects/input/job.md` | Side projects built at work |
| `abilities/input/other_technological_ablities.md` | Other technical skills |
| `abilities/input/personal_abilities.md` | Soft skills, languages spoken |

Each file already contains inline instructions — read the comments before filling it in.

> **Tip — include dates everywhere.** The accuracy verifier will flag any year in
> the generated CV that is not in your notes. Dates in `education.md` and project
> files must be explicit (e.g. `#### 2019–2023`) or the verifier will ask you for
> them interactively.

### 6. (Optional) Pre-process your old CV

If you have an existing CV as a text or LaTeX file, paste it into
`user_data_folders/old_cv/old_cv_from_latex.txt` and run:

```bash
python main.py parse-cv
```

This extracts structured JSON from it, which enriches the profile fed to the LLM.
Not required — the pipeline works from the `.md` files alone.

### 7. (Optional) Enrich your profile

```bash
python main.py enrich-profile
```

Runs a single LLM pass that synthesises all your `.md` notes into a richer
`enriched_profile.json`. Improves Universal CV quality, especially if your notes
are sparse. Skip it on a first run — you can always add it later.

### 8. Customise categories (optional)

The default CV categories are `python_automation`, `data_engineering`, `ai_llm`,
and `backend`. To change them, edit the `CV_CATEGORIES` list near the top of
`generate_cvs.py`. Each category needs an `id`, a `name`, and a `description` that
tells the LLM what hiring managers in that field care about.

### 9. Run

```bash
python generate_cvs.py
```

The pipeline is interactive — it will pause at two points:

1. **After the Universal CV is generated** — it shows you the result and asks for
   approval before continuing to category CVs. You can stop and regenerate here.
2. **Accuracy verifier** — if the LLM made a claim that contradicts your notes, it
   shows you the discrepancy and asks what to do. Answer honestly; fixes are applied
   in-place before rendering.
3. **Contact details** — at the very end it asks for your name, email, phone, etc.
   These are added only to the rendered files and never stored in the database.

Output lands in `cvs_created/`. Each category has its own subfolder with
`cv_data.json`, `cv.html`, `cv.tex`, and `cv.pdf` (if a renderer is installed).

> **Re-running after changes:** use `--force` to regenerate even if output already
> exists. Use `--force-sidebar` if you changed your skills or education section.

---

## CLI reference

### `generate_cvs.py` — main command

```
python generate_cvs.py                          Generate all categories
python generate_cvs.py --category ai_llm        Single category only
python generate_cvs.py --force                  Regenerate (ignore cached output)
python generate_cvs.py --force-sidebar          Regenerate the sidebar lock
python generate_cvs.py --no-latex               Skip LaTeX output
python generate_cvs.py --no-pdf                 Skip HTML→PDF rendering
python generate_cvs.py --skip-check             Skip standards check (faster)
```

### `main.py` — profile preparation

```
python main.py parse-cv                         Parse old CV text → structured JSON
python main.py parse-cv --pii                   Include name/contact in parse (HITL)
python main.py enrich-profile                   LLM-synthesise enriched_profile.json
python main.py enrich-profile --force           Regenerate enriched profile
python main.py status                           Show output stats
```

---

## Output structure

```
cvs_created/
├── sidebar_lock.json               Locked sidebar (same across all CVs)
├── universal/
│   ├── cv_data.json                Structured CV data (source of truth)
│   ├── cv.html                     Styled HTML — open in browser, print to PDF
│   ├── cv.tex                      LaTeX source — compile with pdflatex
│   └── cv.pdf                      Ready-to-send PDF (if Playwright installed)
├── category_python_automation/
├── category_data_engineering/
├── category_ai_llm/
└── category_backend/
    (same files in each subfolder)
```

### Editing the output

- **HTML:** open in a browser, use browser print dialog → Save as PDF
- **LaTeX:** edit `cv.tex`, then run `pdflatex cv.tex` (twice for correct layout)
- **Categories:** add or rename them in `generate_cvs.py` → `CV_CATEGORIES` list

---

## Categories (default)

| ID | Display name | Focus |
|----|--------------|-------|
| `python_automation` | Python Automation & Scripting | Scripts, CLIs, automation tools |
| `data_engineering` | Data Engineering | Pipelines, SQL, Pandas, ETL |
| `ai_llm` | AI / LLM Engineering | Agent frameworks, APIs, prompting |
| `backend` | Backend Development | REST, Django/FastAPI, SQL, Docker |

Add or replace categories in `generate_cvs.py` by editing the `CV_CATEGORIES` list.

---

## LLM models

Uses [OpenRouter](https://openrouter.ai/) to call models in a cost cascade —
cheapest first, escalating on failure or quality threshold.

| Tier | Model | Used for |
|------|-------|----------|
| 1 | `google/gemini-2.0-flash-001` | Offer scoring, quick JSON tasks |
| 2 | `anthropic/claude-haiku-4-5` | Role CVs, grouping |
| 3 | `anthropic/claude-sonnet-4-5` | Universal CV, complex reasoning |
| 4 | `anthropic/claude-opus-4` | Final-pass quality, fallback |

See `llm/list.json` to change the model list or per-task defaults.

---

## Project structure

```
cv_maker/
├── generate_cvs.py          Primary entry point — full CV pipeline
├── main.py                  Profile prep CLI (parse-cv, enrich-profile, status)
├── config.py                Paths, API key loader, LLM cascade config
├── requirements.txt
├── api_keys/
│   └── keys.json.example    Copy to keys.json and fill in your OpenRouter key
├── user_data_folders/       Your input — fill these in (see Quick start)
│   ├── whoami.md
│   ├── roles_aspired/input/
│   ├── work_experience/input/
│   ├── projects/input/
│   ├── abilities/input/
│   ├── education/input/
│   └── old_cv/              Optional: paste old CV text here
├── cv_generator/            Rendering and generation modules
│   ├── universal_cv.py
│   ├── category_cv.py
│   ├── cv_standards.py
│   ├── cv_verifier.py
│   ├── html_renderer.py
│   ├── latex_renderer.py
│   ├── page_checker.py
│   └── templates/cv_template.html
├── user_data/               Profile loading and enrichment
│   ├── profile_loader.py
│   ├── cv_extractor.py
│   └── profile_enricher.py
├── llm/                     LLM client + prompts
│   ├── llm_client.py
│   ├── list.json
│   └── prompts/
├── hitl/                    Human-in-the-loop terminal prompts
│   └── hitl_manager.py
├── database/                SQLite storage (CV records only, no PII)
│   └── db_manager.py
├── logs/                    Generated at runtime
└── cvs_created/             Generated CVs — git-ignored
```

---

## Key design principles

- **No hallucination**: all CV content comes from your notes — the LLM rewrites, never invents
- **Verifier**: cross-checks every generated CV against your raw notes; critical discrepancies are shown to you
- **Sidebar lock**: one sidebar generated once and reused across all CVs for visual consistency
- **HITL**: you approve the Universal CV before category generation starts; contact info is never stored
- **Cascade**: cheapest model used by default, escalates automatically on failure
- **PII last**: name/email/phone added only at the final render step

---

## Troubleshooting

**`keys.json` not found** — copy `api_keys/keys.json.example` to `api_keys/keys.json` and add your key.

**PDF not generated** — install Playwright (`pip install playwright && playwright install chromium`) or MiKTeX/TeX Live for LaTeX PDF.

**LLM returns bad JSON** — the cascade will retry with a stronger model automatically. If all 4 fail, check your API key and quota.

**Education/projects overflow to a third page** — add `break-inside: avoid` to the relevant section in `cv_generator/templates/cv_template.html`, or reduce the page fill threshold in `cv_generator/page_checker.py`.

---

## License

MIT — see [LICENSE](LICENSE) if present, otherwise use freely.
