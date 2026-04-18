# user_data — Profile Loading & Enrichment

This module reads the user's raw Markdown notes, optionally parses an old CV,
and synthesises a structured profile used by the generation pipeline.

---

## `profile_loader.py` — `ProfileLoader`

Reads all `.md` files from `user_data_folders/` and builds:

- A structured Python dict with keys for each profile section
- A single `to_cv_writer_prompt()` string fed directly to the Universal CV LLM

No LLM involved — pure file reading and string assembly.

---

## `cv_extractor.py` — `CVExtractor`

Used by `python main.py parse-cv`.

Reads `user_data_folders/old_cv/old_cv_from_latex.txt` and asks the LLM to
extract structured JSON (experience, education, projects, skills) from it.

The extracted JSON is saved to:
- `user_data_folders/work_experience/input/work_experience_structured.json`
- `user_data_folders/education/input/education_structured.json`

These files supplement the hand-written `.md` notes but do not replace them.

---

## `profile_enricher.py` — `ProfileEnricher`

Used by `python main.py enrich-profile`.

Reads all profile data (`.md` notes + structured JSONs if present) and asks the
LLM to synthesise a single `enriched_profile.json`. This file is a richer, more
consistent representation of the candidate used as optional context during CV
generation.

Not required — the pipeline works without it — but it improves output quality
when the raw notes are sparse or inconsistent.

---

## `raw_profile_reader.py`

Utility: reads all files in `user_data_folders/` and returns a single combined
string. Used by the verifier to provide the "ground truth" document.
