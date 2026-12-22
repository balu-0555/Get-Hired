from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.config import DB_PATH, ensure_dirs

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    external_id TEXT UNIQUE NOT NULL,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    location TEXT DEFAULT '',
    url TEXT DEFAULT '',
    description TEXT DEFAULT '',
    remote_flag INTEGER DEFAULT 0,
    visa_flag INTEGER DEFAULT 0,
    salary TEXT DEFAULT '',
    posted_at TEXT DEFAULT '',
    -- Eligibility gate metadata
    eligibility_tag TEXT DEFAULT 'unclear',
    eligibility_reason TEXT DEFAULT '',
    seniority_tag TEXT DEFAULT 'unclear',
    years_required INTEGER,
    is_eligible INTEGER DEFAULT 1,
    -- Matching metadata
    best_track_id TEXT DEFAULT '',
    best_track_name TEXT DEFAULT '',
    match_score REAL DEFAULT 0.0,
    matched_skills TEXT DEFAULT '[]',
    missing_skills TEXT DEFAULT '[]',
    -- Persisted verdict & fresher analysis (computed once on save / rescore)
    verdict TEXT DEFAULT '',
    verdict_label TEXT DEFAULT '',
    verdict_reason TEXT DEFAULT '',
    fresher_meta_json TEXT DEFAULT '{}',
    scam_flags_json TEXT DEFAULT '[]',
    fresher_checklist_json TEXT DEFAULT '[]',
    score_hash TEXT DEFAULT '',
    -- Application tracking
    status TEXT DEFAULT 'new',
    notes TEXT DEFAULT '',
    applied_at TEXT DEFAULT '',
    updated_at TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_eligible ON jobs(is_eligible);
CREATE INDEX IF NOT EXISTS idx_jobs_eligibility_tag ON jobs(eligibility_tag);
CREATE INDEX IF NOT EXISTS idx_jobs_match_score ON jobs(match_score);

CREATE TABLE IF NOT EXISTS tailored_outputs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL,
    track_id TEXT DEFAULT '',
    pdf_path TEXT DEFAULT '',
    cover_note TEXT DEFAULT '',
    used_ollama INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def get_conn(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    ensure_dirs()
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


_MIGRATION_COLUMNS = [
    ("verdict", "TEXT DEFAULT ''"),
    ("verdict_label", "TEXT DEFAULT ''"),
    ("verdict_reason", "TEXT DEFAULT ''"),
    ("fresher_meta_json", "TEXT DEFAULT '{}'"),
    ("scam_flags_json", "TEXT DEFAULT '[]'"),
    ("fresher_checklist_json", "TEXT DEFAULT '[]'"),
    ("score_hash", "TEXT DEFAULT ''"),
]


def _ensure_columns(conn: sqlite3.Connection) -> None:
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(jobs)").fetchall()}
    for col, col_def in _MIGRATION_COLUMNS:
        if col not in existing:
            conn.execute(f"ALTER TABLE jobs ADD COLUMN {col} {col_def}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_verdict ON jobs(verdict)")


def init_db(db_path: Path | None = None) -> None:
    with get_conn(db_path) as conn:
        conn.executescript(SCHEMA)
        _ensure_columns(conn)


def row_to_job(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    for field in ("matched_skills", "missing_skills"):
        try:
            data[field] = json.loads(data.get(field) or "[]")
        except (json.JSONDecodeError, TypeError):
            data[field] = []
    for json_col, out_key, fallback in (
        ("fresher_meta_json", "fresher_meta", {}),
        ("scam_flags_json", "scam_flags", []),
        ("fresher_checklist_json", "fresher_checklist", []),
    ):
        raw_val = data.get(json_col)
        if raw_val:
            try:
                data[out_key] = json.loads(raw_val)
            except (json.JSONDecodeError, TypeError):
                data[out_key] = fallback
        else:
            data[out_key] = fallback
    data["remote_flag"] = bool(data.get("remote_flag"))
    data["visa_flag"] = bool(data.get("visa_flag"))
    data["is_eligible"] = bool(data.get("is_eligible"))
    return data


def _norm_key(text: str) -> str:
    return " ".join((text or "").lower().strip().split())


_CITY_ALIASES = {
    "bangalore": "bengaluru",
    "gurgaon": "gurugram",
    "trivandrum": "thiruvananthapuram",
    "vizag": "visakhapatnam",
    "mysore": "mysuru",
    "new delhi": "delhi",
}


def extract_city_key(location: str) -> str:
    """Extract normalized primary city key so the same role in different cities is NOT deduplicated."""
    raw = _norm_key(location)
    if not raw:
        return ""
    primary = raw.split(",")[0].strip()
    primary = primary.replace("remote -", "").replace("remote,", "").strip() or primary
    return _CITY_ALIASES.get(primary, primary)


def upsert_job(conn: sqlite3.Connection, job: dict[str, Any]) -> tuple[int, bool]:
    now = utc_now()
    existing = conn.execute(
        "SELECT * FROM jobs WHERE external_id = ?",
        (job["external_id"],),
    ).fetchone()

    # Cross-portal deduplication by company + title + city (keeps the same role in different cities!)
    if not existing:
        comp_key = _norm_key(job.get("company", ""))
        title_key = _norm_key(job.get("title", ""))
        city_key = extract_city_key(job.get("location", ""))
        if comp_key and title_key and comp_key != "unknown":
            candidates = conn.execute(
                "SELECT * FROM jobs WHERE LOWER(TRIM(company)) = ? AND LOWER(TRIM(title)) = ?",
                (comp_key, title_key),
            ).fetchall()
            for cand in candidates:
                cand_city = extract_city_key(cand["location"] or "")
                if cand_city == city_key:
                    existing = cand
                    break

    matched_json = json.dumps(job.get("matched_skills", []))
    missing_json = json.dumps(job.get("missing_skills", []))
    fm_json = json.dumps(job.get("fresher_meta") or {}, ensure_ascii=False)
    scam_json = json.dumps(job.get("scam_flags") or (job.get("fresher_meta") or {}).get("scam_flags") or [], ensure_ascii=False)
    checklist_json = json.dumps(job.get("fresher_checklist") or [], ensure_ascii=False)
    verdict_val = str(job.get("verdict") or "")
    verdict_label = str(job.get("verdict_label") or "")
    verdict_reason = str(job.get("verdict_reason") or "")
    score_hash = str(job.get("score_hash") or "")

    if existing:
        job_id = int(existing["id"])
        # Preserve whichever version has the richer description & better city location
        old_desc = str(existing["description"] or "")
        new_desc = str(job.get("description") or "")
        if len(old_desc) > len(new_desc):
            merged_desc = old_desc
            merged_score = float(existing["match_score"] or 0.0)
            merged_matched = existing["matched_skills"]
            merged_missing = existing["missing_skills"]
            merged_track_id = existing["best_track_id"]
            merged_track_name = existing["best_track_name"]
        else:
            merged_desc = new_desc
            merged_score = float(job.get("match_score", 0.0))
            merged_matched = matched_json
            merged_missing = missing_json
            merged_track_id = job.get("best_track_id", "")
            merged_track_name = job.get("best_track_name", "")

        conn.execute(
            """
            UPDATE jobs SET
                title = ?, company = ?, location = ?, url = ?, description = ?,
                remote_flag = ?, visa_flag = ?, salary = ?, posted_at = ?,
                eligibility_tag = ?, eligibility_reason = ?, seniority_tag = ?,
                years_required = ?, is_eligible = ?, best_track_id = ?,
                best_track_name = ?, match_score = ?, matched_skills = ?,
                missing_skills = ?, verdict = ?, verdict_label = ?,
                verdict_reason = ?, fresher_meta_json = ?, scam_flags_json = ?,
                fresher_checklist_json = ?, score_hash = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                job["title"],
                job["company"],
                job.get("location", "") or existing["location"],
                job.get("url", "") or existing["url"],
                merged_desc,
                int(bool(job.get("remote_flag") or existing["remote_flag"])),
                int(bool(job.get("visa_flag") or existing["visa_flag"])),
                job.get("salary", "") or existing["salary"],
                job.get("posted_at", "") or existing["posted_at"],
                job.get("eligibility_tag", "unclear"),
                job.get("eligibility_reason", ""),
                job.get("seniority_tag", "unclear"),
                job.get("years_required"),
                int(bool(job.get("is_eligible", True))),
                merged_track_id,
                merged_track_name,
                merged_score,
                merged_matched,
                merged_missing,
                verdict_val,
                verdict_label,
                verdict_reason,
                fm_json,
                scam_json,
                checklist_json,
                score_hash,
                now,
                job_id,
            ),
        )
        return job_id, False

    cur = conn.execute(
        """
        INSERT INTO jobs (
            external_id, source, title, company, location, url, description,
            remote_flag, visa_flag, salary, posted_at,
            eligibility_tag, eligibility_reason, seniority_tag, years_required,
            is_eligible, best_track_id, best_track_name, match_score,
            matched_skills, missing_skills, verdict, verdict_label,
            verdict_reason, fresher_meta_json, scam_flags_json,
            fresher_checklist_json, score_hash, status, notes, applied_at,
            updated_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            job["external_id"],
            job["source"],
            job["title"],
            job["company"],
            job.get("location", ""),
            job.get("url", ""),
            job.get("description", ""),
            int(bool(job.get("remote_flag"))),
            int(bool(job.get("visa_flag"))),
            job.get("salary", ""),
            job.get("posted_at", ""),
            job.get("eligibility_tag", "unclear"),
            job.get("eligibility_reason", ""),
            job.get("seniority_tag", "unclear"),
            job.get("years_required"),
            int(bool(job.get("is_eligible", True))),
            job.get("best_track_id", ""),
            job.get("best_track_name", ""),
            float(job.get("match_score", 0.0)),
            matched_json,
            missing_json,
            verdict_val,
            verdict_label,
            verdict_reason,
            fm_json,
            scam_json,
            checklist_json,
            score_hash,
            job.get("status", "new"),
            job.get("notes", ""),
            job.get("applied_at", ""),
            now,
            now,
        ),
    )
    return int(cur.lastrowid), True
