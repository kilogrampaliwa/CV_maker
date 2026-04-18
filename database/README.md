# database — SQLite Storage

Stores CV generation records in a local SQLite database (`cv_maker.db`).

**No personal data is stored here.** Name, email, and phone are never written
to the database — they are added only to rendered output files at the final step.

---

## `db_manager.py` — `DBManager`

Manages the `cvs` table which tracks generated CV versions:

| Column | Type | Description |
|--------|------|-------------|
| `id` | INTEGER | Auto-increment primary key |
| `category` | TEXT | CV category ID (e.g. `python_automation`) |
| `generated_at` | TEXT | ISO timestamp |
| `cv_data_path` | TEXT | Path to `cv_data.json` |
| `html_path` | TEXT | Path to `cv.html` |
| `pdf_path` | TEXT | Path to `cv.pdf` (null if not rendered) |

---

## Notes

- The database file is git-ignored (`cv_maker.db`)
- The database is created automatically on first run
- It is not required for the pipeline — deleting it causes no data loss
  (the generated CVs in `cvs_created/` are the source of truth)
