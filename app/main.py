from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import STATIC_DIR, ensure_dirs
from app.db import get_conn, init_db, row_to_job, upsert_job, utc_now
from app.eligibility import ELIGIBILITY_LABELS, compute_verdict, evaluate_eligibility
from app.fresher_meta import extract_fresher_meta
from app.matcher import compute_skill_gaps, match_job_to_profile, split_jd_requirements
from app.ollama_client import check_ollama, generate_cover_note, generate_tailored_summary
from app.prefill import launch_prefill_assist
from app.profile import flatten_skills, load_profile, save_profile
from app.resume_import import extract_resume_facts_from_pdf
from app.resume_pdf import build_tailoring_draft, generate_tailored_pdf
from app.sources.arbeitnow import fetch_arbeitnow
from app.sources.ats import fetch_ashby, fetch_greenhouse, fetch_lever
from app.sources.base import normalize_posting
from app.sources.himalayas import fetch_himalayas
from app.sources.jobicy import fetch_jobicy
from app.sources.jobspy_source import fetch_jobspy
from app.sources.remoteok import fetch_remoteok
from app.sources.remotive import fetch_remotive

VALID_STATUSES = {"new", "saved", "applied", "oa", "interview", "offer", "rejected", "skipped"}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_dirs()
    init_db()
    load_profile()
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


class ManualJobRequest(BaseModel):
    title: str
    company: str
    location: str = "Remote"
    url: str = ""
    description: str = ""
    remote_flag: bool = False
    visa_flag: bool = False
    salary: str = ""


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


def _enrich_and_save_jobs(raw_jobs: list[dict[str, Any]], profile: dict[str, Any]) -> dict[str, int]:
    prefs = profile.get("preferences") or {}
    inserted = 0
    updated = 0
    with get_conn() as conn:
        for raw in raw_jobs:
            elig = evaluate_eligibility(raw, prefs)
            match = match_job_to_profile(raw, profile)
            merged = {**raw, **elig, **match}
            _job_id, is_new = upsert_job(conn, merged)
            if is_new:
                inserted += 1
            else:
                updated += 1
    return {"inserted": inserted, "updated": updated, "total": len(raw_jobs)}


def _rescore_all_jobs(profile: dict[str, Any]) -> int:
    prefs = profile.get("preferences") or {}
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM jobs").fetchall()
        count = 0
        for row in rows:
            job = row_to_job(row)
            elig = evaluate_eligibility(job, prefs)
            match = match_job_to_profile(job, profile)
            merged = {**job, **elig, **match}
            upsert_job(conn, merged)
            count += 1
    return count


@app.get("/api/health")
async def health() -> dict[str, Any]:
    ollama = await check_ollama()
    return {"status": "ok", "ollama": ollama}


@app.get("/api/stats")
def get_stats() -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM jobs").fetchall()
        status_rows = conn.execute(
            "SELECT status, COUNT(*) as cnt FROM jobs GROUP BY status"
        ).fetchall()
        elig_rows = conn.execute(
            "SELECT eligibility_tag, COUNT(*) as cnt FROM jobs GROUP BY eligibility_tag"
        ).fetchall()
        track_rows = conn.execute(
            "SELECT best_track_name, COUNT(*) as cnt FROM jobs WHERE is_eligible = 1 GROUP BY best_track_name"
        ).fetchall()

    verdict_counts = {"apply": 0, "check": 0, "blocked": 0}
    for r in rows:
        jd = row_to_job(r)
        fm = extract_fresher_meta(jd.get("title", ""), jd.get("description", ""))
        v = compute_verdict(jd, fm.get("scam_flags"))
        verdict_counts[v["verdict"]] = verdict_counts.get(v["verdict"], 0) + 1

    return {
        "total_jobs": len(rows),
        "eligible_jobs": verdict_counts["apply"],
        "verdict_counts": verdict_counts,
        "by_status": {r["status"]: r["cnt"] for r in status_rows},
        "by_eligibility": {r["eligibility_tag"]: r["cnt"] for r in elig_rows},
        "by_track": {r["best_track_name"] or "General": r["cnt"] for r in track_rows},
        "eligibility_labels": ELIGIBILITY_LABELS,
    }


@app.get("/api/profile")
def api_get_profile() -> dict[str, Any]:
    profile = load_profile()
    return {"profile": profile, "flat_skills": flatten_skills(profile)}


@app.put("/api/profile")
def api_save_profile(payload: ProfilePayload) -> dict[str, Any]:
    # Reject empty or partial saves so projects/skills/preferences can never be wiped accidentally.
    required_sections = {"identity", "preferences", "skills"}
    if not required_sections.issubset(payload.model_fields_set) or not payload.identity:
        raise HTTPException(
            status_code=400,
            detail="Refusing empty or partial profile save. Include identity, preferences, and skills.",
        )
    saved = save_profile(payload.model_dump())
    rescored = _rescore_all_jobs(saved)
    return {"profile": saved, "flat_skills": flatten_skills(saved), "rescored_jobs": rescored}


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


@app.post("/api/jobs/fetch")
async def api_fetch_jobs(req: FetchRequest) -> dict[str, Any]:
    profile = load_profile()
    raw_jobs: list[dict[str, Any]] = []
    source_results: dict[str, Any] = {}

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

    async def _timed_fetch(src: str, fn: Any) -> tuple[str, list[dict[str, Any]], list[str], float, str | None]:
        t0 = time.perf_counter()
        try:
            res = await fn(query=req.query, limit=req.limit_per_source)
            elapsed = round(time.perf_counter() - t0, 2)
            if isinstance(res, tuple):
                items, board_errs = res
                return src, items, board_errs, elapsed, None
            return src, res, [], elapsed, None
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
    return {"summary": summary, "sources": source_results}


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
    elig = evaluate_eligibility(raw, profile.get("preferences") or {})
    match = match_job_to_profile(raw, profile)
    merged = {**raw, **elig, **match, "status": "new"}
    with get_conn() as conn:
        job_id, _ = upsert_job(conn, merged)
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return row_to_job(row)


@app.get("/api/jobs")
def api_list_jobs(
    eligible_only: bool = Query(default=False),
    eligibility_tag: str = Query(default=""),
    seniority_tag: str = Query(default=""),
    track_id: str = Query(default=""),
    status: str = Query(default=""),
    q: str = Query(default=""),
    sort: str = Query(default="match_score"),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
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
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(title LIKE ? OR company LIKE ? OR location LIKE ? OR description LIKE ?)")
        params.extend([like, like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_map = {
        "match_score": "match_score DESC, id DESC",
        "newest": "id DESC",
        "company": "company ASC, match_score DESC",
    }
    order_sql = order_map.get(sort, "match_score DESC, id DESC")

    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM jobs {where_sql} ORDER BY {order_sql} LIMIT ?",
            [*params, limit],
        ).fetchall()

    profile = load_profile()
    prefs = profile.get("preferences") or {}
    enriched_jobs: list[dict[str, Any]] = []
    verdict_counts = {"apply": 0, "check": 0, "blocked": 0}
    for r in rows:
        jd = row_to_job(r)
        fm = extract_fresher_meta(jd.get("title", ""), jd.get("description", ""))
        v = compute_verdict(jd, fm.get("scam_flags"))
        jd["fresher_meta"] = fm
        jd["evidence"] = evaluate_eligibility(jd, prefs).get("evidence", [])
        jd["verdict"] = v["verdict"]
        jd["verdict_label"] = v["verdict_label"]
        jd["verdict_reason"] = v["verdict_reason"]
        verdict_counts[v["verdict"]] = verdict_counts.get(v["verdict"], 0) + 1
        enriched_jobs.append(jd)

    return {"jobs": enriched_jobs, "verdict_counts": verdict_counts}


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
    fm = extract_fresher_meta(job_dict.get("title", ""), job_dict.get("description", ""))
    v = compute_verdict(job_dict, fm.get("scam_flags"))
    return {
        "job": {**job_dict, **v},
        "tailored_outputs": [dict(t) for t in tailored],
        "requirements": req_breakdown,
        "fresher_meta": fm,
        "evidence": evaluate_eligibility(job_dict, profile.get("preferences") or {}).get("evidence", []),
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


@app.post("/api/jobs/{job_id}/prefill")
async def api_prefill_job(job_id: int) -> dict[str, Any]:
    """Launch a visible Chromium browser pre-filling standard fields & uploading the latest tailored PDF.
    Never auto-submits; user reviews, solves any CAPTCHA, and clicks Submit manually.
    """
    profile = load_profile()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Job not found")
        job = row_to_job(row)
        latest = conn.execute(
            "SELECT pdf_path FROM tailored_outputs WHERE job_id = ? ORDER BY id DESC LIMIT 1",
            (job_id,),
        ).fetchone()

    url = str(job.get("url") or "").strip()
    if not url or not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="Job does not have a valid application URL.")

    try:
        import playwright  # noqa: F401
    except ImportError as exc:
        raise HTTPException(
            status_code=501,
            detail="Playwright is not installed. Run: pip install playwright && playwright install chromium",
        ) from exc

    pdf_path = str(latest["pdf_path"]) if latest and latest["pdf_path"] else ""
    asyncio.create_task(launch_prefill_assist(url, profile, pdf_path))
    return {
        "status": "launched",
        "url": url,
        "pdf_attached": bool(pdf_path and Path(pdf_path).exists()),
        "auto_submitted": False,
        "message": "Chromium opened with pre-filled fields. Review everything, solve any CAPTCHA, and click Submit yourself.",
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
