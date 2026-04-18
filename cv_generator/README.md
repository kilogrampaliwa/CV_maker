# cv_generator — CV Generation & Rendering

This module contains the CV generation pipeline and all renderers.

---

## Modules

### `universal_cv.py`
Calls the LLM with `llm/prompts/universal_cv.md` to write the Universal CV from
the user's raw profile notes. The Universal CV is the base document — all category
CVs are derived from it.

### `category_cv.py`
Takes the Universal CV JSON + category-specific quality standards and rewrites the
CV for a specific job type. Uses `llm/prompts/category_cv.md`.

### `cv_standards.py`
Before generating each category CV, this module asks the LLM what strong CVs look
like for that job category in the current market. Returns a structured list of
requirements used to guide the category rewrite.

### `cv_verifier.py`
Cross-checks the generated CV JSON against the candidate's raw notes.

- Only **critical** concerns are shown to the user (minor ones are silently logged)
- Dismissed concerns are remembered for the session (same flag never shown twice)
- If the notes don't contain a data point (hallucinated detail), the user is asked
  directly for the correct value
- Confirmed issues with a correction note are patched in `cv_data` in-place

### `html_renderer.py`
Renders `cv_data` dict → styled HTML using Jinja2 and `templates/cv_template.html`.
Optionally renders HTML → PDF via Playwright (headless Chromium).

### `latex_renderer.py`
Renders `cv_data` dict → `.tex` file using Python string templates.
Optionally compiles → PDF via `pdflatex`.

### `page_checker.py`
Visual fill checker. Takes a Playwright screenshot of the last A4 page of the
rendered HTML and asks a vision LLM what percentage of the main body column is
filled. If fill < 60%, the caller adds more projects and re-renders.

---

## Templates

### `templates/cv_template.html`
Jinja2 HTML template for the two-column CV layout:
- Left column: dark sidebar (name, contact, skills, education)
- Right column: white main body (summary, experience, projects)

Customise colors by editing the CSS variables at the top of the file.
The sidebar content is locked via `cvs_created/sidebar_lock.json` — regenerate it
with `--force-sidebar` if you change your skills or contact section.

---

## Sidebar lock

To keep all CV versions visually consistent, the sidebar is generated once from
the Universal CV and saved to `cvs_created/sidebar_lock.json`. Every subsequent
category CV uses the same sidebar. Use `--force-sidebar` to regenerate it.

---

## Adding a new category

1. Add an entry to `CV_CATEGORIES` in `generate_cvs.py`
2. The pipeline will automatically run standards check + category generation for it
3. No changes needed in this module
