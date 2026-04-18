"""
SQLite database manager for CV Maker.
Handles offers, offer groups, and CV records.
All write operations are logged to LOG_DB.
"""

import json
import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from config import DB_PATH, LOG_DB

# ── Logger ─────────────────────────────────────────────────────────────────────
logger = logging.getLogger("database")
logger.setLevel(logging.DEBUG)
_fh = logging.FileHandler(LOG_DB, encoding="utf-8")
_fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logger.addHandler(_fh)


# ── Schema ─────────────────────────────────────────────────────────────────────
_SCHEMA = """
CREATE TABLE IF NOT EXISTS offers (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source          TEXT    NOT NULL,
    external_id     TEXT,
    title           TEXT    NOT NULL,
    company         TEXT,
    location        TEXT,
    salary_min      REAL,
    salary_max      REAL,
    salary_currency TEXT    DEFAULT 'PLN',
    salary_type     TEXT,
    employment_type TEXT,
    seniority       TEXT,
    remote          TEXT,
    description     TEXT,
    requirements    TEXT,
    tech_stack      TEXT,
    url             TEXT,
    scraped_at      TEXT,
    match_score     REAL    DEFAULT NULL,
    filtered        INTEGER DEFAULT 0,
    group_id        INTEGER,
    FOREIGN KEY (group_id) REFERENCES offer_groups(id)
);

CREATE TABLE IF NOT EXISTS offer_groups (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    description TEXT,
    created_at  TEXT
);

CREATE TABLE IF NOT EXISTS cvs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    cv_type     TEXT    NOT NULL,
    name        TEXT    NOT NULL,
    role        TEXT,
    group_id    INTEGER,
    offer_id    INTEGER,
    folder_path TEXT,
    created_at  TEXT,
    FOREIGN KEY (group_id)  REFERENCES offer_groups(id),
    FOREIGN KEY (offer_id)  REFERENCES offers(id)
);
"""


class DBManager:
    """Thread-safe SQLite wrapper with structured logging."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.executescript(_SCHEMA)
        logger.info("Database initialised at %s", self.db_path)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ── Offers ─────────────────────────────────────────────────────────────────

    def insert_offer(self, offer: dict) -> int:
        """Insert a new offer. Returns the new row id."""
        cols = [
            "source", "external_id", "title", "company", "location",
            "salary_min", "salary_max", "salary_currency", "salary_type",
            "employment_type", "seniority", "remote", "description",
            "requirements", "tech_stack", "url", "scraped_at",
        ]
        values = {c: offer.get(c) for c in cols}
        # Serialise list fields
        for field in ("requirements", "tech_stack"):
            if isinstance(values[field], list):
                values[field] = json.dumps(values[field], ensure_ascii=False)
        values.setdefault("scraped_at", datetime.utcnow().isoformat())

        placeholders = ", ".join(f":{c}" for c in values)
        sql = f"INSERT INTO offers ({', '.join(values)}) VALUES ({placeholders})"
        with self._conn() as conn:
            cur = conn.execute(sql, values)
            row_id = cur.lastrowid
        logger.info("Inserted offer id=%s title=%r source=%s", row_id, offer.get("title"), offer.get("source"))
        return row_id

    def offer_exists(self, source: str, external_id: str) -> bool:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id FROM offers WHERE source=? AND external_id=?",
                (source, external_id),
            ).fetchone()
        return row is not None

    def get_offers(
        self,
        filtered: Optional[bool] = None,
        group_id: Optional[int] = None,
        source: Optional[str] = None,
    ) -> list[dict]:
        conditions = []
        params: list[Any] = []
        if filtered is not None:
            conditions.append("filtered=?")
            params.append(1 if filtered else 0)
        if group_id is not None:
            conditions.append("group_id=?")
            params.append(group_id)
        if source is not None:
            conditions.append("source=?")
            params.append(source)
        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        with self._conn() as conn:
            rows = conn.execute(f"SELECT * FROM offers {where}", params).fetchall()
        return [dict(r) for r in rows]

    def update_offer(self, offer_id: int, fields: dict) -> None:
        for field in ("requirements", "tech_stack"):
            if field in fields and isinstance(fields[field], list):
                fields[field] = json.dumps(fields[field], ensure_ascii=False)
        set_clause = ", ".join(f"{k}=?" for k in fields)
        with self._conn() as conn:
            conn.execute(
                f"UPDATE offers SET {set_clause} WHERE id=?",
                list(fields.values()) + [offer_id],
            )
        logger.info("Updated offer id=%s fields=%s", offer_id, list(fields.keys()))

    def delete_offer(self, offer_id: int) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM offers WHERE id=?", (offer_id,))
        logger.info("Deleted offer id=%s", offer_id)

    def delete_offers_batch(self, offer_ids: list[int]) -> None:
        with self._conn() as conn:
            conn.executemany("DELETE FROM offers WHERE id=?", [(i,) for i in offer_ids])
        logger.info("Deleted %d offers: %s", len(offer_ids), offer_ids)

    # ── Offer groups ───────────────────────────────────────────────────────────

    def insert_group(self, name: str, description: str = "") -> int:
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO offer_groups (name, description, created_at) VALUES (?,?,?)",
                (name, description, datetime.utcnow().isoformat()),
            )
            row_id = cur.lastrowid
        logger.info("Created offer group id=%s name=%r", row_id, name)
        return row_id

    def get_groups(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM offer_groups").fetchall()
        return [dict(r) for r in rows]

    def assign_offer_to_group(self, offer_id: int, group_id: int) -> None:
        self.update_offer(offer_id, {"group_id": group_id})

    # ── CVs ────────────────────────────────────────────────────────────────────

    def insert_cv(self, cv_type: str, name: str, folder_path: str,
                  role: str = None, group_id: int = None, offer_id: int = None) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO cvs (cv_type, name, role, group_id, offer_id, folder_path, created_at)"
                " VALUES (?,?,?,?,?,?,?)",
                (cv_type, name, role, group_id, offer_id, folder_path,
                 datetime.utcnow().isoformat()),
            )
            row_id = cur.lastrowid
        logger.info("Inserted CV id=%s type=%s name=%r", row_id, cv_type, name)
        return row_id

    def get_cvs(self, cv_type: str = None) -> list[dict]:
        where = "WHERE cv_type=?" if cv_type else ""
        params = [cv_type] if cv_type else []
        with self._conn() as conn:
            rows = conn.execute(f"SELECT * FROM cvs {where}", params).fetchall()
        return [dict(r) for r in rows]
