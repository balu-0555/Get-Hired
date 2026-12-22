from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, File, HTTPException, Query, Response, UploadFile
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import DATA_DIR, STATIC_DIR, ensure_dirs
from app.db import get_conn, init_db, row_to_job, upsert_job, utc_now
from app.eligibility import ELIGIBILITY_LABELS, compute_verdict, evaluate_eligibility
from app.fresher_meta import build_fresher_checklist, extract_fresher_meta
from app.matcher import compute_skill_gaps, match_job_to_profile, split_jd_requirements
from app.bullet_rewriter import rewrite_selected_bullets
from app.github_import import import_github_projects
from app.ollama_client import check_ollama, generate_cover_note, generate_tailored_summary
from app.profile import flatten_skills, load_profile, save_profile
from app.resume_import import extract_resume_facts_from_pdf
from app.resume_pdf import build_tailoring_draft, generate_tailored_pdf, select_best_bullets
from app.sources.arbeitnow import fetch_arbeitnow
from app.sources.ats import fetch_ashby, fetch_greenhouse, fetch_lever
from app.sources.base import normalize_posting
from app.sources.himalayas import fetch_himalayas
from app.sources.jobicy import fetch_jobicy
from app.sources.jobspy_source import fetch_jobspy
from app.sources.query_expansion import expand_queries_by_track
from app.sources.remoteok import fetch_remoteok
from app.sources.remotive import fetch_remotive

VALID_STATUSES = {"new", "saved", "applied", "oa", "interview", "offer", "rejected", "skipped"}
# Bump RULES_VERSION whenever eligibility, matching, verdict, fresher_meta, or scam rules change.
# Startup detects stale hashes and triggers a background re-score automatically.
RULES_VERSION = "2"


def _needs_startup_rescore() -> int:
    """Count jobs missing persisted verdict/score_hash or stamped with an older RULES_VERSION."""
    prefix = f"v{RULES_VERSION}:"
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) FROM jobs
            WHERE verdict IS NULL OR verdict = ''
               OR score_hash IS NULL OR score_hash = ''
               OR score_hash NOT LIKE ?
            """,
            (f"{prefix}%",),
        ).fetchone()
    return int(row[0]) if row else 0


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_dirs()
    init_db()
    profile = load_profile()
    stale_count = _needs_startup_rescore()
    if stale_count > 0:
        timing_log.info("startup detected %d jobs needing rescore (RULES_VERSION=%s); starting background rescore", stale_count, RULES_VERSION)
        _start_background_rescore(profile)
    yield


app = FastAPI(title="Get-Hired", version="0.1.0", lifespan=lifespan)
# Protect local profile/data from DNS rebinding attacks.
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["127.0.0.1", "localhost", "testserver", "::1"],
)


@app.middleware("http")
async def _no_stale_static_cache(request, call_next):
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


class PreferencesPayload(BaseModel):
    experience_level: str = "fresher"
    max_years_required: int = Field(default=1, ge=0, le=15)
    home_country: str = "India"
    preferred_cities: list[str] = Field(default_factory=list)
    include_india_remote: bool = True
    include_worldwide_remote: bool = True
    include_visa_sponsorship: bool = True
    spoken_languages: list[str] = Field(default_factory=lambda: ["English"])


class ProfilePayload(BaseModel):
    identity: dict[str, Any] = Field(default_factory=dict)
    preferences: PreferencesPayload = Field(default_factory=PreferencesPayload)
    skills: dict[str, list[str]] = Field(default_factory=dict)
    core_skills: list[str] = Field(default_factory=list)
    never_on_resumes: list[str] = Field(default_factory=list)
    role_tracks: list[dict[str, Any]] = Field(default_factory=list)
    education: list[dict[str, Any]] = Field(default_factory=list)
    projects: list[dict[str, Any]] = Field(default_factory=list)
    experience: list[dict[str, Any]] = Field(default_factory=list)
    certifications: list[Any] = Field(default_factory=list)


class FetchRequest(BaseModel):
    query: str = ""
    sources: list[str] = Field(
        default_factory=lambda: ["remotive", "arbeitnow", "remoteok", "jobicy", "himalayas", "greenhouse", "lever", "ashby"]
    )
    limit_per_source: int = Field(default=25, ge=5, le=80)
    expand_tracks: bool = False


class ManualJobRequest(BaseModel):
    title: str
    company: str
    location: str = "Remote"
    url: str = ""
    description: str = ""
    remote_flag: bool = False
    visa_flag: bool = False
    salary: str = ""


class VerdictFeedbackRequest(BaseModel):
    verdict: str
    is_correct: bool
    expected_verdict: str = ""
    note: str = ""


class JobUpdateRequest(BaseModel):
    status: str | None = None
    notes: str | None = None


class TailorDraftRequest(BaseModel):
    track_id: str = ""
    use_ollama: bool = False
    extra_skills: list[str] = Field(default_factory=list)


class TailorRequest(BaseModel):
    track_id: str = ""
    use_ollama: bool = False
    model: str = ""
    extra_skills: list[str] = Field(default_factory=list)
    persist_extra_skills: bool = False
    overrides: dict[str, Any] | None = None


_LOCATION_ALIASES: dict[str, list[str]] = {
    "hyderabad": ["hyderabad", "ts, india", "telangana"],
    "bengaluru": ["bengaluru", "bangalore", "ka, india", "karnataka"],
    "chennai": ["chennai", "tn, india", "tamil nadu"],
    "pune": ["pune", "mh, india"],
    "mumbai": ["mumbai", "navi mumbai", "thane", "mh, india"],
    "noida": ["noida", "up, india"],
    "gurugram": ["gurugram", "gurgaon", "hr, india", "haryana"],
    "delhi": ["delhi", "new delhi", "dl, india", "ncr"],
    "kolkata": ["kolkata", "wb, india", "west bengal"],
    "telangana": ["telangana", "ts, india", "hyderabad"],
    "karnataka": ["karnataka", "ka, india", "bengaluru", "bangalore", "mysuru"],
    "maharashtra": ["maharashtra", "mh, india", "pune", "mumbai", "nagpur"],
    "tamil nadu": ["tamil nadu", "tn, india", "chennai", "coimbatore"],
    "andhra pradesh": ["andhra pradesh", "ap, india", "visakhapatnam", "vizag"],
    "kerala": ["kerala", "kl, india", "kochi", "trivandrum", "thiruvananthapuram"],
    "gujarat": ["gujarat", "gj, india", "ahmedabad", "surat"],
    "india": ["india"],
}


def _build_location_sql(locations_csv: str) -> tuple[str, list[Any]]:
    items = [x.strip().lower() for x in (locations_csv or "").split(",") if x.strip()]
    if not items:
        return "", []
    or_parts: list[str] = []
    params: list[Any] = []
    for item in items:
        if item == "remote":
            or_parts.append("(remote_flag = 1 OR LOWER(location) LIKE ? OR LOWER(eligibility_tag) LIKE ?)")
            params.extend(["%remote%", "%worldwide%"])
        else:
            terms = _LOCATION_ALIASES.get(item, [item])
            for t in terms:
                or_parts.append("LOWER(location) LIKE ?")
                params.append(f"%{t}%")
    return f"({' OR '.join(or_parts)})", params


def _profile_score_hash(profile: dict[str, Any]) -> str:
    payload = {
        "rules_version": RULES_VERSION,
        "preferences": profile.get("preferences") or {},
        "skills": profile.get("skills") or {},
        "core_skills": profile.get("core_skills") or [],
        "role_tracks": profile.get("role_tracks") or [],
        "education": profile.get("education") or [],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def _job_score_hash(job: dict[str, Any], prof_hash: str) -> str:
    raw = "|".join([
        RULES_VERSION,
        prof_hash,
        str(job.get("title") or ""),
        str(job.get("company") or ""),
        str(job.get("location") or ""),
        str(int(bool(job.get("remote_flag")))),
        str(int(bool(job.get("visa_flag")))),
        str(job.get("salary") or ""),
        str(job.get("description") or ""),
    ])
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]
    return f"v{RULES_VERSION}:{digest}"


def _enrich_job_record(raw: dict[str, Any], profile: dict[str, Any], prof_hash: str) -> dict[str, Any]:
    """Compute eligibility, match, fresher_meta, scam flags, checklist, and verdict ONCE."""
    prefs = profile.get("preferences") or {}
    elig = evaluate_eligibility(raw, prefs)
    match = match_job_to_profile(raw, profile)
    fm = extract_fresher_meta(str(raw.get("title") or ""), str(raw.get("description") or ""))
    checklist = build_fresher_checklist(
        title=str(raw.get("title") or ""),
        description=str(raw.get("description") or ""),
        salary=str(raw.get("salary") or ""),
        profile=profile,
        fm=fm,
    )
    scam_flags = fm.get("scam_flags") or []
    candidate = {**raw, **elig, **match}
    v = compute_verdict(candidate, scam_flags)
    return {
        **candidate,
        "fresher_meta": fm,
        "scam_flags": scam_flags,
        "fresher_checklist": checklist,
        "verdict": v["verdict"],
        "verdict_label": v["verdict_label"],
        "verdict_reason": v["verdict_reason"],
        "score_hash": _job_score_hash(raw, prof_hash),
    }


def _enrich_and_save_jobs(raw_jobs: list[dict[str, Any]], profile: dict[str, Any]) -> dict[str, int]:
    prof_hash = _profile_score_hash(profile)
    inserted = 0
    updated = 0
    with get_conn() as conn:
        for raw in raw_jobs:
            merged = _enrich_job_record(raw, profile, prof_hash)
            _job_id, is_new = upsert_job(conn, merged)
            if is_new:
                inserted += 1
            else:
                updated += 1
    return {"inserted": inserted, "updated": updated, "total": len(raw_jobs)}


timing_log = logging.getLogger("get_hired.timing")
logging.basicConfig(level=logging.INFO)

_rescore_lock = threading.Lock()
_rescore_state: dict[str, Any] = {
    "running": False,
    "done": 0,
    "skipped": 0,
    "total": 0,
    "percent": 100,
    "elapsed_ms": 0.0,
    "error": "",
    "run_id": 0,
}


def _rescore_all_jobs(profile: dict[str, Any], run_id: int | None = None, force: bool = False) -> int:
    t0 = time.perf_counter()
    prof_hash = _profile_score_hash(profile)
    now = utc_now()
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM jobs").fetchall()
        total = len(rows)
        with _rescore_lock:
            _rescore_state.update({
                "running": True,
                "done": 0,
                "skipped": 0,
                "total": total,
                "percent": 0 if total else 100,
                "error": "",
            })
        count = 0
        skipped = 0
        pending_updates: list[tuple[Any, ...]] = []
        for row in rows:
            if run_id is not None and _rescore_state.get("run_id") != run_id:
                break
            job = row_to_job(row)
            new_hash = _job_score_hash(job, prof_hash)
            if not force and job.get("verdict") and job.get("score_hash") == new_hash:
                skipped += 1
                count += 1
            else:
                m = _enrich_job_record(job, profile, prof_hash)
                pending_updates.append((
                    m.get("eligibility_tag", "unclear"),
                    m.get("eligibility_reason", ""),
                    m.get("seniority_tag", "unclear"),
                    m.get("years_required"),
                    int(bool(m.get("is_eligible", True))),
                    m.get("best_track_id", ""),
                    m.get("best_track_name", ""),
                    float(m.get("match_score", 0.0)),
                    json.dumps(m.get("matched_skills", [])),
                    json.dumps(m.get("missing_skills", [])),
                    str(m.get("verdict") or ""),
                    str(m.get("verdict_label") or ""),
                    str(m.get("verdict_reason") or ""),
                    json.dumps(m.get("fresher_meta") or {}, ensure_ascii=False),
                    json.dumps(m.get("scam_flags") or [], ensure_ascii=False),
                    json.dumps(m.get("fresher_checklist") or [], ensure_ascii=False),
                    str(m.get("score_hash") or ""),
                    now,
                    int(job["id"]),
                ))
                count += 1
            if count % 25 == 0 or count == total:
                with _rescore_lock:
                    _rescore_state["done"] = count
                    _rescore_state["skipped"] = skipped
                    _rescore_state["percent"] = int(round((count / total) * 100)) if total else 100
        if pending_updates:
            conn.executemany(
                """
                UPDATE jobs SET
                    eligibility_tag = ?, eligibility_reason = ?, seniority_tag = ?,
                    years_required = ?, is_eligible = ?, best_track_id = ?,
                    best_track_name = ?, match_score = ?, matched_skills = ?,
                    missing_skills = ?, verdict = ?, verdict_label = ?,
                    verdict_reason = ?, fresher_meta_json = ?, scam_flags_json = ?,
                    fresher_checklist_json = ?, score_hash = ?, updated_at = ?
                WHERE id = ?
                """,
                pending_updates,
            )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    with _rescore_lock:
        if run_id is None or _rescore_state.get("run_id") == run_id:
            _rescore_state.update({
                "running": False,
                "done": count,
                "skipped": skipped,
                "total": total,
                "percent": 100,
                "elapsed_ms": elapsed_ms,
            })
    timing_log.info("rescore_all_jobs total=%d skipped=%d elapsed_ms=%.2f force=%s", count, skipped, elapsed_ms, force)
    return count


def _start_background_rescore(profile: dict[str, Any]) -> int:
    with _rescore_lock:
        _rescore_state["run_id"] = int(_rescore_state.get("run_id", 0)) + 1
        run_id = _rescore_state["run_id"]
        _rescore_state.update({"running": True, "done": 0, "total": 0, "percent": 0, "error": ""})

    def _worker() -> None:
        try:
            _rescore_all_jobs(profile, run_id=run_id)
        except Exception as exc:
            with _rescore_lock:
                _rescore_state.update({"running": False, "error": str(exc)})
            timing_log.exception("background rescore failed")

    t = threading.Thread(target=_worker, name=f"rescore-{run_id}", daemon=True)
    t.start()
    return run_id


@app.get("/api/rescore/status")
def api_rescore_status() -> dict[str, Any]:
    with _rescore_lock:
        return dict(_rescore_state)


@app.get("/api/health")
async def health() -> dict[str, Any]:
    ollama = await check_ollama()
    return {"status": "ok", "ollama": ollama}


@app.get("/api/stats")
def get_stats(response: Response, locations: str = Query(default="")) -> dict[str, Any]:
    """Use pure SQL COUNT / GROUP BY queries against persisted columns (sub-10ms even on 10k jobs)."""
    t0 = time.perf_counter()
    loc_sql, loc_params = _build_location_sql(locations)
    where_sql = f"WHERE {loc_sql}" if loc_sql else ""
    elig_where = f"WHERE is_eligible = 1 AND {loc_sql}" if loc_sql else "WHERE is_eligible = 1"
    with get_conn() as conn:
        total_jobs = int(conn.execute(f"SELECT COUNT(*) FROM jobs {where_sql}", loc_params).fetchone()[0])
        verdict_rows = conn.execute(
            f"SELECT COALESCE(NULLIF(verdict, ''), 'check') AS v, COUNT(*) AS cnt FROM jobs {where_sql} GROUP BY v",
            loc_params,
        ).fetchall()
        status_rows = conn.execute(
            f"SELECT status, COUNT(*) as cnt FROM jobs {where_sql} GROUP BY status",
            loc_params,
        ).fetchall()
        elig_rows = conn.execute(
            f"SELECT eligibility_tag, COUNT(*) as cnt FROM jobs {where_sql} GROUP BY eligibility_tag",
            loc_params,
        ).fetchall()
        track_rows = conn.execute(
            f"SELECT best_track_name, COUNT(*) as cnt FROM jobs {elig_where} GROUP BY best_track_name",
            loc_params,
        ).fetchall()

    verdict_counts = {"apply": 0, "check": 0, "blocked": 0}
    for r in verdict_rows:
        vk = str(r["v"] or "check").lower()
        if vk in verdict_counts:
            verdict_counts[vk] += int(r["cnt"])
        else:
            verdict_counts["check"] += int(r["cnt"])

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    response.headers["X-Timing-Ms"] = str(elapsed_ms)
    timing_log.info("GET /api/stats total=%d elapsed_ms=%.2f", total_jobs, elapsed_ms)

    return {
        "total_jobs": total_jobs,
        "eligible_jobs": verdict_counts["apply"],
        "verdict_counts": verdict_counts,
        "by_status": {r["status"]: r["cnt"] for r in status_rows},
        "by_eligibility": {r["eligibility_tag"]: r["cnt"] for r in elig_rows},
        "by_track": {r["best_track_name"] or "General": r["cnt"] for r in track_rows},
        "eligibility_labels": ELIGIBILITY_LABELS,
        "timing_ms": elapsed_ms,
    }


@app.get("/api/profile")
def api_get_profile() -> dict[str, Any]:
    profile = load_profile()
    return {"profile": profile, "flat_skills": flatten_skills(profile)}


@app.put("/api/profile")
def api_save_profile(payload: ProfilePayload, response: Response) -> dict[str, Any]:
    t0 = time.perf_counter()
    # Reject empty or partial saves so projects/skills/preferences can never be wiped accidentally.
    required_sections = {"identity", "preferences", "skills"}
    if not required_sections.issubset(payload.model_fields_set) or not payload.identity:
        raise HTTPException(
            status_code=400,
            detail="Refusing empty or partial profile save. Include identity, preferences, and skills.",
        )
    saved = save_profile(payload.model_dump())
    run_id = _start_background_rescore(saved)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    response.headers["X-Timing-Ms"] = str(elapsed_ms)
    timing_log.info("PUT /api/profile save_ms=%.2f rescore_run_id=%d", elapsed_ms, run_id)
    return {
        "profile": saved,
        "flat_skills": flatten_skills(saved),
        "rescoring": True,
        "rescore_run_id": run_id,
        "rescored_jobs": 0,
        "timing_ms": elapsed_ms,
    }


class GitHubImportRequest(BaseModel):
    url_or_user: str
    limit: int = Field(default=8, ge=1, le=12)


@app.post("/api/profile/import-github")
async def api_import_github(req: GitHubImportRequest) -> dict[str, Any]:
    """Fetch public GitHub repos for review (does NOT save to profile automatically)."""
    try:
        return await import_github_projects(req.url_or_user, limit=req.limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"GitHub API returned HTTP {exc.response.status_code}") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"GitHub import failed: {exc}") from exc


@app.post("/api/profile/import-pdf")
async def api_import_pdf(file: UploadFile = File(...)) -> dict[str, Any]:
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Please upload a PDF file")
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="PDF file exceeds 10 MB limit")
    try:
        extracted = extract_resume_facts_from_pdf(content)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Could not parse PDF file. Ensure it is a valid, uncorrupted PDF.") from exc
    return {"extracted": extracted}


@app.get("/api/fetch/expand")
def api_expand_fetch_queries(query: str = Query(default="")) -> dict[str, Any]:
    profile = load_profile()
    return expand_queries_by_track(query, profile)


@app.post("/api/jobs/fetch")
async def api_fetch_jobs(req: FetchRequest) -> dict[str, Any]:
    profile = load_profile()
    raw_jobs: list[dict[str, Any]] = []
    source_results: dict[str, Any] = {}

    expansion = expand_queries_by_track(req.query, profile) if req.expand_tracks else {
        "base_query": req.query.strip(),
        "synonyms": [],
        "by_track": {},
        "queries": [req.query.strip()] if req.query.strip() else [""],
    }
    queries_to_run = expansion["queries"][:4] if req.expand_tracks else [req.query]
    if not queries_to_run:
        queries_to_run = [""]

    fetchers = {
        "remotive": fetch_remotive,
        "arbeitnow": fetch_arbeitnow,
        "remoteok": fetch_remoteok,
        "jobicy": fetch_jobicy,
        "himalayas": fetch_himalayas,
        "greenhouse": fetch_greenhouse,
        "lever": fetch_lever,
        "ashby": fetch_ashby,
        "jobspy": fetch_jobspy,
    }
    # ATS board scrapers fetch company boards once; only keyword search boards benefit from synonym retries
    keyword_sources = {"jobspy", "remotive", "arbeitnow", "himalayas", "jobicy"}

    async def _timed_fetch(src: str, fn: Any) -> tuple[str, list[dict[str, Any]], list[str], float, str | None]:
        t0 = time.perf_counter()
        try:
            src_queries = queries_to_run if (req.expand_tracks and src in keyword_sources) else [queries_to_run[0]]
            all_items: list[dict[str, Any]] = []
            all_errs: list[str] = []
            seen_ext: set[str] = set()
            for q_item in src_queries:
                res = await fn(query=q_item, limit=req.limit_per_source)
                if isinstance(res, tuple):
                    items, board_errs = res
                    all_errs.extend(board_errs)
                else:
                    items = res
                for it in items:
                    ext = str(it.get("external_id") or "")
                    if ext and ext in seen_ext:
                        continue
                    if ext:
                        seen_ext.add(ext)
                    all_items.append(it)
            elapsed = round(time.perf_counter() - t0, 2)
            return src, all_items, all_errs, elapsed, None
        except Exception as exc:
            elapsed = round(time.perf_counter() - t0, 2)
            return src, [], [], elapsed, str(exc)

    t_all = time.perf_counter()
    active_sources = [(src, fetchers[src]) for src in req.sources if src in fetchers]
    results = await asyncio.gather(*(_timed_fetch(src, fn) for src, fn in active_sources))
    total_elapsed = round(time.perf_counter() - t_all, 2)

    for src, items, board_errs, elapsed, err in results:
        if err is not None:
            source_results[src] = {"fetched": 0, "error": err, "elapsed_sec": elapsed}
        else:
            raw_jobs.extend(items)
            board_err_msg = "; ".join(board_errs[:5]) + (f" (+{len(board_errs)-5} more)" if len(board_errs) > 5 else "") if board_errs else None
            source_results[src] = {"fetched": len(items), "error": board_err_msg, "elapsed_sec": elapsed}

    summary = _enrich_and_save_jobs(raw_jobs, profile)
    summary["elapsed_sec"] = total_elapsed
    return {
        "summary": summary,
        "sources": source_results,
        "expanded_queries": queries_to_run if req.expand_tracks else [],
        "by_track": expansion.get("by_track", {}),
    }


@app.post("/api/jobs/manual")
def api_add_manual_job(req: ManualJobRequest) -> dict[str, Any]:
    profile = load_profile()
    # Include company, title, and location so distinct jobs sharing a careers portal URL never overwrite each other.
    unique_key = f"{req.company.strip().lower()}:{req.title.strip().lower()}:{req.location.strip().lower()}:{req.url.strip()}"
    raw = normalize_posting(
        source="manual",
        unique_key=unique_key,
        title=req.title,
        company=req.company,
        location=req.location,
        url=req.url,
        description=req.description,
        remote_flag=req.remote_flag,
        visa_flag=req.visa_flag,
        salary=req.salary,
    )
    prof_hash = _profile_score_hash(profile)
    merged = {**_enrich_job_record(raw, profile, prof_hash), "status": "new"}
    with get_conn() as conn:
        job_id, _ = upsert_job(conn, merged)
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return row_to_job(row)


def _parse_iso_dt(raw: str) -> datetime | None:
    s = str(raw or "").strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        try:
            return datetime.strptime(s[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            return None


def _compute_age_info(posted_at: str, created_at: str = "", now: datetime | None = None) -> dict[str, Any]:
    ref = now or datetime.now(timezone.utc)
    dt = _parse_iso_dt(posted_at) or _parse_iso_dt(created_at)
    if dt is None:
        return {"age_days": 0, "age_label": "", "is_stale": False, "sort_ts": ""}
    days = max(0, int((ref - dt).total_seconds() // 86400))
    if days == 0:
        label = "today"
    elif days == 1:
        label = "1d ago"
    elif days < 14:
        label = f"{days}d ago"
    elif days < 60:
        label = f"{days // 7}w ago"
    else:
        label = f"{days}d ago"
    return {"age_days": days, "age_label": label, "is_stale": days > 30, "sort_ts": dt.isoformat()}


@app.get("/api/jobs")
def api_list_jobs(
    response: Response,
    eligible_only: bool = Query(default=False),
    eligibility_tag: str = Query(default=""),
    seniority_tag: str = Query(default=""),
    track_id: str = Query(default=""),
    status: str = Query(default=""),
    locations: str = Query(default=""),
    q: str = Query(default=""),
    sort: str = Query(default="match_score"),
    hide_older_than_days: int | None = Query(default=None, ge=1, le=365),
    limit: int = Query(default=100, ge=1, le=1000),
) -> dict[str, Any]:
    """Read precomputed verdicts, fresher_meta, and scam_flags straight from SQLite (zero regex per request)."""
    t0 = time.perf_counter()
    clauses: list[str] = []
    params: list[Any] = []

    if eligible_only:
        clauses.append("is_eligible = 1")
    if eligibility_tag:
        clauses.append("eligibility_tag = ?")
        params.append(eligibility_tag)
    if seniority_tag:
        clauses.append("seniority_tag = ?")
        params.append(seniority_tag)
    if track_id:
        clauses.append("best_track_id = ?")
        params.append(track_id)
    if status:
        clauses.append("status = ?")
        params.append(status)
    loc_sql, loc_params = _build_location_sql(locations)
    if loc_sql:
        clauses.append(loc_sql)
        params.extend(loc_params)
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(title LIKE ? OR company LIKE ? OR location LIKE ? OR description LIKE ?)")
        params.extend([like, like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_map = {
        "match_score": "match_score DESC, id DESC",
        "newest": "COALESCE(NULLIF(posted_at, ''), created_at) DESC, id DESC",
        "company": "company ASC, match_score DESC",
    }
    order_sql = order_map.get(sort, "match_score DESC, id DESC")

    with get_conn() as conn:
        rows = conn.execute(
            f"""
            SELECT id, external_id, source, title, company, location, url,
                   remote_flag, visa_flag, salary, posted_at,
                   eligibility_tag, eligibility_reason, seniority_tag, years_required,
                   is_eligible, best_track_id, best_track_name, match_score,
                   matched_skills, missing_skills, verdict, verdict_label,
                   verdict_reason, fresher_meta_json, scam_flags_json,
                   status, notes, applied_at, updated_at, created_at
            FROM jobs {where_sql} ORDER BY {order_sql} LIMIT ?
            """,
            [*params, limit],
        ).fetchall()

    now_utc = datetime.now(timezone.utc)
    enriched_jobs: list[dict[str, Any]] = []
    verdict_counts = {"apply": 0, "check": 0, "blocked": 0}
    hidden_stale = 0
    for r in rows:
        jd = row_to_job(r)
        age = _compute_age_info(jd.get("posted_at", ""), jd.get("created_at", ""), now_utc)
        if hide_older_than_days is not None and age["age_days"] > hide_older_than_days:
            hidden_stale += 1
            continue
        if not jd.get("verdict"):
            v = compute_verdict(jd, jd.get("scam_flags") or [])
            jd["verdict"] = v["verdict"]
            jd["verdict_label"] = v["verdict_label"]
            jd["verdict_reason"] = v["verdict_reason"]
        jd["evidence"] = []
        jd["age_days"] = age["age_days"]
        jd["age_label"] = age["age_label"]
        jd["is_stale"] = age["is_stale"]
        verdict_counts[jd["verdict"]] = verdict_counts.get(jd["verdict"], 0) + 1
        enriched_jobs.append(jd)

    if sort == "newest":
        enriched_jobs.sort(key=lambda x: (x.get("age_days", 9999), -(x.get("id") or 0)))

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    response.headers["X-Timing-Ms"] = str(elapsed_ms)
    timing_log.info("GET /api/jobs rows=%d returned=%d hidden_stale=%d elapsed_ms=%.2f", len(rows), len(enriched_jobs), hidden_stale, elapsed_ms)

    return {
        "jobs": enriched_jobs,
        "verdict_counts": verdict_counts,
        "hidden_stale": hidden_stale,
        "timing_ms": elapsed_ms,
    }


@app.get("/api/jobs/{job_id}")
def api_get_job(job_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Job not found")
        tailored = conn.execute(
            "SELECT * FROM tailored_outputs WHERE job_id = ? ORDER BY id DESC",
            (job_id,),
        ).fetchall()
    job_dict = row_to_job(row)
    profile = load_profile()
    user_skills_low = {s.lower() for s in flatten_skills(profile)}
    split_reqs = split_jd_requirements(job_dict.get("description", ""))
    req_breakdown = {
        "must_have_matched": [s for s in split_reqs["must_have"] if s.lower() in user_skills_low],
        "must_have_missing": [s for s in split_reqs["must_have"] if s.lower() not in user_skills_low],
        "nice_matched": [s for s in split_reqs["nice_to_have"] if s.lower() in user_skills_low],
        "nice_missing": [s for s in split_reqs["nice_to_have"] if s.lower() not in user_skills_low],
    }
    fm = job_dict.get("fresher_meta") or {}
    checklist = job_dict.get("fresher_checklist") or []
    if not fm or not job_dict.get("verdict"):
        fm = extract_fresher_meta(job_dict.get("title", ""), job_dict.get("description", ""))
        checklist = build_fresher_checklist(
            title=job_dict.get("title", ""),
            description=job_dict.get("description", ""),
            salary=job_dict.get("salary", ""),
            profile=profile,
            fm=fm,
        )
        v = compute_verdict(job_dict, fm.get("scam_flags"))
    else:
        v = {
            "verdict": job_dict["verdict"],
            "verdict_label": job_dict.get("verdict_label") or job_dict["verdict"].title(),
            "verdict_reason": job_dict.get("verdict_reason") or "",
        }
    return {
        "job": {**job_dict, **v},
        "tailored_outputs": [dict(t) for t in tailored],
        "requirements": req_breakdown,
        "fresher_meta": fm,
        "fresher_checklist": checklist,
        "evidence": evaluate_eligibility(job_dict, profile.get("preferences") or {}).get("evidence", []),
    }


VERDICT_FEEDBACK_PATH = DATA_DIR / "verdict_feedback.jsonl"


def _load_verdict_feedback() -> list[dict[str, Any]]:
    if not VERDICT_FEEDBACK_PATH.exists():
        return []
    out: list[dict[str, Any]] = []
    with VERDICT_FEEDBACK_PATH.open("r", encoding="utf-8") as fh:
        for line in fh:
            ln = line.strip()
            if not ln:
                continue
            try:
                out.append(json.loads(ln))
            except json.JSONDecodeError:
                continue
    return out


@app.post("/api/jobs/{job_id}/verdict-feedback")
def api_save_verdict_feedback(job_id: int, req: VerdictFeedbackRequest) -> dict[str, Any]:
    if req.verdict not in {"apply", "check", "blocked"}:
        raise HTTPException(status_code=400, detail=f"Invalid verdict: {req.verdict}")
    if req.expected_verdict and req.expected_verdict not in {"apply", "check", "blocked"}:
        raise HTTPException(status_code=400, detail=f"Invalid expected_verdict: {req.expected_verdict}")
    with get_conn() as conn:
        row = conn.execute("SELECT id, title, company FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Job not found")
    ensure_dirs()
    record = {
        "job_id": job_id,
        "verdict": req.verdict,
        "is_correct": bool(req.is_correct),
        "expected_verdict": req.expected_verdict,
        "note": req.note.strip(),
        "saved_at": utc_now(),
    }
    VERDICT_FEEDBACK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with VERDICT_FEEDBACK_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    all_records = _load_verdict_feedback()
    return {
        "saved": True,
        "record": record,
        "total_labels": len(all_records),
        "file": str(VERDICT_FEEDBACK_PATH.name),
    }


@app.get("/api/verdict-feedback")
def api_list_verdict_feedback() -> dict[str, Any]:
    records = _load_verdict_feedback()
    total = len(records)
    correct = sum(1 for r in records if r.get("is_correct"))
    return {
        "total": total,
        "correct": correct,
        "incorrect": total - correct,
        "accuracy_pct": round((correct / total) * 100.0, 1) if total else None,
        "records": records,
    }


@app.patch("/api/jobs/{job_id}")
def api_update_job(job_id: int, req: JobUpdateRequest) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Job not found")

        updates: list[str] = ["updated_at = ?"]
        params: list[Any] = [utc_now()]

        if req.status is not None:
            if req.status not in VALID_STATUSES:
                raise HTTPException(status_code=400, detail=f"Invalid status: {req.status}")
            updates.append("status = ?")
            params.append(req.status)
            if req.status == "applied" and not row["applied_at"]:
                updates.append("applied_at = ?")
                params.append(utc_now())

        if req.notes is not None:
            updates.append("notes = ?")
            params.append(req.notes)

        params.append(job_id)
        conn.execute(f"UPDATE jobs SET {', '.join(updates)} WHERE id = ?", params)
        updated = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return row_to_job(updated)


@app.delete("/api/jobs/{job_id}")
def api_delete_job(job_id: int) -> dict[str, bool]:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Job not found")
    return {"deleted": True}


class RewriteBulletsRequest(BaseModel):
    track_id: str = ""
    selected_experience: list[int] = Field(default_factory=list)
    selected_projects: list[int] = Field(default_factory=list)
    model: str = ""


@app.post("/api/jobs/{job_id}/rewrite-bullets")
async def api_rewrite_bullets(job_id: int, req: RewriteBulletsRequest) -> dict[str, Any]:
    """Rewrite selected experience & project bullets using local Ollama (or optional cloud API)
    with a Resume-Matcher-style anti-hallucination critic verifying numbers, tools, and company names.
    """
    profile = load_profile()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Job not found")
        job = row_to_job(row)

    draft = build_tailoring_draft(job, profile, track_id=req.track_id)
    exp_list = profile.get("experience") or []
    proj_list = profile.get("projects") or []
    exp_indices = req.selected_experience if req.selected_experience else draft["selected_experience"]
    proj_indices = req.selected_projects if req.selected_projects else draft["selected_projects"]
    chosen_exp = [exp_list[i] for i in exp_indices if isinstance(i, int) and 0 <= i < len(exp_list)]
    chosen_proj = [proj_list[i] for i in proj_indices if isinstance(i, int) and 0 <= i < len(proj_list)]

    return await rewrite_selected_bullets(
        job=job,
        profile=profile,
        selected_experience=chosen_exp,
        selected_projects=chosen_proj,
        select_project_bullets_fn=select_best_bullets,
        model=req.model,
    )


@app.post("/api/jobs/{job_id}/tailor-draft")
async def api_tailor_draft(job_id: int, req: TailorDraftRequest) -> dict[str, Any]:
    profile = load_profile()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Job not found")
        job = row_to_job(row)

    draft = build_tailoring_draft(job, profile, track_id=req.track_id, extra_skills=req.extra_skills)
    exp_list = profile.get("experience") or []
    proj_list = profile.get("projects") or []
    chosen_exp = [exp_list[i] for i in draft["selected_experience"] if 0 <= i < len(exp_list)]
    chosen_proj = [proj_list[i] for i in draft["selected_projects"] if 0 <= i < len(proj_list)]
    summary, used_ollama = await generate_tailored_summary(
        job,
        profile,
        headline=draft["headline"],
        extra_skills=req.extra_skills,
        use_ollama=req.use_ollama,
        selected_experience=chosen_exp,
        selected_projects=chosen_proj,
    )
    draft["summary"] = summary
    draft["summary_used_ollama"] = used_ollama

    exp_options = [
        {
            "index": i,
            "label": f"{e.get('role', '')} — {e.get('company', '')} ({e.get('duration', '')})",
            "reason": draft.get("experience_reasons", {}).get(i, ""),
        }
        for i, e in enumerate(exp_list)
    ]
    proj_options = [
        {
            "index": i,
            "label": f"{p.get('name', '')}",
            "reason": draft.get("project_reasons", {}).get(i, ""),
        }
        for i, p in enumerate(proj_list)
    ]
    cert_options = [
        {"index": i, "label": str(c.get("name", "")) if isinstance(c, dict) else str(c)}
        for i, c in enumerate(profile.get("certifications") or [])
    ]

    return {
        "draft": draft,
        "options": {
            "experience": exp_options,
            "projects": proj_options,
            "certifications": cert_options,
        },
        "missing_skills": job.get("missing_skills") or [],
    }


@app.post("/api/jobs/{job_id}/preview-pdf")
def api_preview_pdf(job_id: int, req: TailorRequest) -> FileResponse:
    """Generate a live preview PDF for the full-page Resume Studio with page count header."""
    from pypdf import PdfReader

    profile = load_profile()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Job not found")
        job = row_to_job(row)

    cleaned_extra = [str(s).strip() for s in req.extra_skills if str(s).strip()]
    track_id = req.track_id or job.get("best_track_id", "")
    pdf_path = generate_tailored_pdf(
        job,
        profile,
        track_id=track_id,
        extra_skills=cleaned_extra,
        overrides=req.overrides,
    )
    page_count = len(PdfReader(str(pdf_path)).pages)
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        headers={
            "X-PDF-Pages": str(page_count),
            "Cache-Control": "no-store",
            "Content-Disposition": f'inline; filename="{pdf_path.name}"',
        },
    )


@app.post("/api/jobs/{job_id}/tailor")
async def api_tailor_job(job_id: int, req: TailorRequest) -> dict[str, Any]:
    profile = load_profile()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Job not found")
        job = row_to_job(row)

    cleaned_extra: list[str] = []
    seen_extra: set[str] = set()
    for skill in req.extra_skills:
        s = str(skill).strip()
        if s and s.lower() not in seen_extra:
            cleaned_extra.append(s)
            seen_extra.add(s.lower())

    # Optionally save newly confirmed skills into the Master Profile so future jobs match them
    saved_to_profile: list[str] = []
    if cleaned_extra and req.persist_extra_skills:
        existing_low = {s.lower() for s in flatten_skills(profile)}
        skills_block = profile.setdefault("skills", {})
        extra_group = skills_block.setdefault("confirmed_extra", [])
        for s in cleaned_extra:
            if s.lower() not in existing_low:
                extra_group.append(s)
                saved_to_profile.append(s)
                existing_low.add(s.lower())
        if saved_to_profile:
            profile = save_profile(profile)
            _rescore_all_jobs(profile)

    track_id = req.track_id or job.get("best_track_id", "")
    pdf_path = generate_tailored_pdf(
        job,
        profile,
        track_id=track_id,
        extra_skills=cleaned_extra,
        overrides=req.overrides,
    )

    cover_note, used_ollama = await generate_cover_note(
        job,
        profile,
        track_id=track_id,
        model=req.model,
        use_ollama=req.use_ollama,
        extra_skills=cleaned_extra,
    )

    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO tailored_outputs (job_id, track_id, pdf_path, cover_note, used_ollama, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (job_id, track_id, str(pdf_path), cover_note, int(used_ollama), utc_now()),
        )
        out_id = int(cur.lastrowid)

    return {
        "id": out_id,
        "job_id": job_id,
        "track_id": track_id,
        "pdf_filename": pdf_path.name,
        "download_url": f"/api/tailored/{out_id}/pdf",
        "cover_note": cover_note,
        "used_ollama": used_ollama,
        "extra_skills_added": cleaned_extra,
        "saved_to_profile": saved_to_profile,
    }


@app.get("/api/tailored/{output_id}/pdf")
def api_download_pdf(output_id: int) -> FileResponse:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM tailored_outputs WHERE id = ?",
            (output_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Tailored output not found")
    path = Path(row["pdf_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="PDF file missing on disk")
    return FileResponse(path, media_type="application/pdf", filename=path.name)


@app.get("/api/skill-gaps")
def api_skill_gaps(
    eligible_only: bool = Query(default=True),
    track_id: str = Query(default=""),
    limit: int = Query(default=20, ge=5, le=50),
) -> dict[str, Any]:
    clauses: list[str] = []
    params: list[Any] = []
    if eligible_only:
        clauses.append("is_eligible = 1")
    if track_id:
        clauses.append("best_track_id = ?")
        params.append(track_id)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with get_conn() as conn:
        rows = conn.execute(f"SELECT * FROM jobs {where_sql}", params).fetchall()
    jobs = [row_to_job(r) for r in rows]
    return {
        "jobs_analyzed": len(jobs),
        "skill_gaps": compute_skill_gaps(jobs, top_n=limit),
    }


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
