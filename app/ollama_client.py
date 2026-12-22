from __future__ import annotations

import re
from typing import Any

import httpx

from app.config import OLLAMA_BASE_URL, OLLAMA_MODEL
from app.profile import flatten_skills

# Phrases indicating the LLM fabricated experience/tasks outside the candidate's verified profile.
_CLAIM_STOP_PHRASES = [
    "desktop support",
    "help desk",
    "helpdesk",
    "customer service",
    "sales target",
    "manage a team",
    "led a team",
    "years of industry",
    "production outage",
]


_COMPANY_SUFFIX_RE = re.compile(
    r"[\s,]+(?:inc\.?|ltd\.?|pvt\.?\s*ltd\.?|pvt\.?|llc\.?|corp\.?|corporation|co\.?|llp\.?|gmbh)\s*$",
    re.IGNORECASE,
)


def _normalize_company_name(name: str) -> str:
    cleaned = (name or "").strip()
    for _ in range(2):
        cleaned = _COMPANY_SUFFIX_RE.sub("", cleaned).strip()
    return cleaned.lower()


def verify_summary_facts(
    summary: str,
    profile: dict[str, Any],
    company: str = "",
) -> tuple[bool, str]:
    """Reject LLM summaries that claim tasks/roles/skills not backed by the verified profile
    or mention the target company name at all (with or without suffixes like 'Inc.').
    """
    s_low = (summary or "").lower()
    if not s_low.strip():
        return False, "empty summary"

    profile_blob = str(profile).lower()

    # Never mention the target company name in a resume summary (case-insensitive, with or without Inc./Ltd./etc.)
    comp_raw = (company or "").strip().lower()
    comp_core = _normalize_company_name(company)
    for variant in {comp_raw, comp_core}:
        if variant and len(variant) >= 3 and re.search(rf"\b{re.escape(variant)}\b", s_low):
            return False, f"mentions target company '{company}'"

    # Check common invented task claims (e.g., "including desktop support tasks")
    for phrase in _CLAIM_STOP_PHRASES:
        if phrase in s_low and phrase not in profile_blob:
            return False, f"unsupported claim: '{phrase}'"

    # Check "including ... tasks" clauses referencing words absent from profile
    for m in re.finditer(r"\bincluding\s+([^.;]{3,50}?)\s+tasks?\b", s_low):
        claimed = m.group(1).strip()
        if claimed and claimed not in profile_blob:
            return False, f"unsupported task claim: '{claimed} tasks'"

    # Never invent internship/project experience when profile has none
    if not profile.get("experience") and re.search(r"\bintern(?:ed|ship|ships)?\b", s_low):
        return False, "claims internship with empty experience"
    if not profile.get("projects") and re.search(r"\bprojects?\b", s_low):
        return False, "claims projects with empty projects list"

    return True, ""


PREFERRED_MODELS = ["qwen2.5:3b", "llama3.2:3b", "qwen2.5:1.5b"]


async def check_ollama() -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{OLLAMA_BASE_URL}/api/tags")
            resp.raise_for_status()
            data = resp.json()
            models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
            if OLLAMA_MODEL and OLLAMA_MODEL in models:
                selected = OLLAMA_MODEL
            else:
                selected = next((m for m in PREFERRED_MODELS if m in models), models[0] if models else "")
            return {"available": True, "models": models, "default_model": selected}
    except Exception:
        return {"available": False, "models": [], "default_model": ""}


async def generate_tailored_summary(
    job: dict[str, Any],
    profile: dict[str, Any],
    headline: str = "",
    extra_skills: list[str] | None = None,
    use_ollama: bool = False,
    model: str = "",
    selected_experience: list[dict[str, Any]] | None = None,
    selected_projects: list[dict[str, Any]] | None = None,
) -> tuple[str, bool]:
    """Generate a concise 2-sentence job-specific resume summary strictly from verified facts.
    Deterministic by default; mentions ONLY experience & projects appearing in that PDF.
    """
    confirmed_extra = [str(s).strip() for s in (extra_skills or []) if str(s).strip()]
    matched = list(dict.fromkeys([*(job.get("matched_skills") or []), *confirmed_extra]))
    edu = (profile.get("education") or [{}])[0]
    degree = edu.get("degree", "B.Tech graduate")
    role_name = headline or job.get("title", "Software Engineer")
    skills_str = ", ".join(matched[:6]) if matched else ", ".join(flatten_skills(profile)[:6])

    shown_exp = selected_experience if selected_experience is not None else (profile.get("experience") or [])
    shown_proj = selected_projects if selected_projects is not None else (profile.get("projects") or [])

    if shown_exp and shown_proj:
        exp_names = ", ".join(f"{e.get('role', 'Intern')} at {e.get('company', '')}".strip() for e in shown_exp[:2])
        proj_names = ", ".join(str(p.get("name", "")).split("–")[0].strip() for p in shown_proj[:2])
        bg_clause = f"Includes experience ({exp_names}) and projects ({proj_names})."
    elif shown_exp:
        exp_names = ", ".join(f"{e.get('role', 'Intern')} at {e.get('company', '')}".strip() for e in shown_exp[:2])
        bg_clause = f"Includes experience ({exp_names})."
    elif shown_proj:
        proj_names = ", ".join(str(p.get("name", "")).split("–")[0].strip() for p in shown_proj[:2])
        bg_clause = f"Demonstrated through hands-on projects ({proj_names})."
    else:
        bg_clause = "Brings strong academic foundations and readiness to contribute and learn quickly."

    fallback = (
        f"{degree} targeting the {role_name} role with hands-on skills in {skills_str}. "
        f"{bg_clause}"
    )

    if not use_ollama:
        return fallback, False

    status = await check_ollama()
    chosen_model = model or status.get("default_model", "")
    if not status["available"] or not chosen_model:
        return fallback, False

    prompt = (
        "Write a crisp 2-sentence resume summary (max 45 words) tailored to the target job.\n"
        "STRICT RULES:\n"
        "- NO invented years of experience, companies, or skills.\n"
        "- Use ONLY facts from VERIFIED PROFILE.\n"
        "- Do NOT use buzzwords like 'passionate', 'rockstar', or 'synergy'.\n"
        "- Output ONLY the 2 sentences.\n\n"
        f"VERIFIED PROFILE:\n"
        f"Degree: {degree}\n"
        f"Target Headline: {role_name}\n"
        f"Relevant Verified Skills: {skills_str}\n"
        f"Experience: {', '.join(str(e.get('role', '')) + ' at ' + str(e.get('company', '')) for e in (profile.get('experience') or []))}\n\n"
        f"TARGET JOB: {job.get('title', '')} at {job.get('company', '')}\n"
        f"JD Excerpt: {str(job.get('description', ''))[:600]}\n"
    )
    try:
        async with httpx.AsyncClient(timeout=35.0) as client:
            resp = await client.post(
                f"{OLLAMA_BASE_URL}/api/generate",
                json={"model": chosen_model, "prompt": prompt, "stream": False},
            )
            resp.raise_for_status()
            text = (resp.json().get("response") or "").strip().strip('"')
            if text and len(text.split()) <= 65:
                ok, _reason = verify_summary_facts(text, profile, company=str(job.get("company", "")))
                if ok:
                    return text, True
                return fallback, False
    except Exception:
        pass
    return fallback, False


async def generate_cover_note(
    job: dict[str, Any],
    profile: dict[str, Any],
    track_id: str = "",
    model: str = "",
    use_ollama: bool = True,
    extra_skills: list[str] | None = None,
) -> tuple[str, bool]:
    """Generate a concise, fact-guarded cover note. Falls back cleanly if Ollama is unavailable."""
    identity = profile.get("identity") or {}
    name = identity.get("full_name", "Candidate")
    confirmed_extra = [str(s).strip() for s in (extra_skills or []) if str(s).strip()]
    matched = list(dict.fromkeys([*(job.get("matched_skills") or []), *confirmed_extra]))
    projects = profile.get("projects") or []

    # Pick most relevant project
    best_proj = None
    for proj in projects:
        tracks = proj.get("tracks") or []
        if track_id and track_id in tracks:
            best_proj = proj
            break
    if not best_proj and projects:
        best_proj = projects[0]

    proj_line = ""
    if best_proj:
        bullets = best_proj.get("bullets") or []
        proj_line = f"In my project '{best_proj.get('name', '')}'" + (f", {bullets[0]}" if bullets else ".")

    # Deterministic fallback cover note (zero hallucination, always works offline)
    matched_str = ", ".join(matched[:6]) if matched else ", ".join(flatten_skills(profile)[:6])
    fallback = (
        f"Hi {job.get('company', 'Hiring')} Team,\n\n"
        f"I'm {name}, applying for the {job.get('title', 'role')} position. "
        f"My hands-on skills directly relevant to this role include {matched_str}.\n\n"
        f"{proj_line}\n\n"
        f"I'd love the opportunity to contribute, learn quickly from your team, and discuss how I can add value.\n\n"
        f"Best regards,\n{name}\n{identity.get('email', '')}"
    ).strip()

    if not use_ollama:
        return fallback, False

    status = await check_ollama()
    chosen_model = model or status.get("default_model", "")
    if not status["available"] or not chosen_model:
        return fallback, False

    skills_verified = ", ".join(flatten_skills(profile))
    prompt = (
        "You are a concise, honest career assistant. Write a 120-160 word cover note for a job application.\n"
        "STRICT FACT-GUARD RULES:\n"
        "- Use ONLY skills, education, and projects explicitly listed under VERIFIED PROFILE.\n"
        "- NEVER invent years of experience, companies, metrics, or skills not listed.\n"
        "- Keep tone confident, humble, and direct (suitable for a fresher or junior applicant).\n\n"
        f"VERIFIED PROFILE:\n"
        f"Name: {name}\n"
        f"Summary: {identity.get('summary', '')}\n"
        f"Verified Skills: {skills_verified}\n"
        f"Top Project: {best_proj.get('name', 'N/A') if best_proj else 'N/A'} — "
        f"{(best_proj.get('bullets') or [''])[0] if best_proj else ''}\n\n"
        f"TARGET JOB:\n"
        f"Title: {job.get('title', '')}\n"
        f"Company: {job.get('company', '')}\n"
        f"Matched Skills: {', '.join(matched)}\n"
        f"Missing Skills (DO NOT claim these!): {', '.join(job.get('missing_skills') or [])}\n\n"
        "Write only the cover note text."
    )

    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                f"{OLLAMA_BASE_URL}/api/generate",
                json={"model": chosen_model, "prompt": prompt, "stream": False},
            )
            resp.raise_for_status()
            text = (resp.json().get("response") or "").strip()
            if text:
                return text, True
    except Exception:
        pass

    return fallback, False
