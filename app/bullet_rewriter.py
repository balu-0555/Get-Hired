from __future__ import annotations

import os
import re
from typing import Any

import httpx

from app.config import OLLAMA_BASE_URL, OLLAMA_MODEL
from app.matcher import extract_skills_from_text
from app.ollama_client import _normalize_company_name, check_ollama
from app.profile import flatten_skills

# Matches numeric claims like 50%, 1,200, 3x, 40+, 2.5, etc.
_NUM_RE = re.compile(r"\b\d+(?:,\d{3})*(?:\.\d+)?(?:\s*%|\s*x|\+)?", re.IGNORECASE)
_WEAK_OPENERS_RE = re.compile(r"^(?:responsible\s+for|helped\s+with|worked\s+on|assisted\s+with|duties\s+included)\s+", re.IGNORECASE)


def _extract_numbers(text: str) -> set[str]:
    out: set[str] = set()
    for m in _NUM_RE.findall(text or ""):
        norm = re.sub(r"[\s,]+", "", m.lower())
        if norm:
            out.add(norm)
    return out


def verify_bullet_rewrite(
    original: str,
    rewritten: str,
    allowed_skills: set[str],
    company: str = "",
) -> tuple[bool, str]:
    """Resume-Matcher-style anti-hallucination critic for a single rewritten bullet.

    Rejects any rewrite that:
      - is empty or excessively verbose (>36 words or >1.65x original length)
      - invents a NEW number/metric not in the original bullet
      - drops an EXISTING number/metric from the original bullet
      - mentions the target company name (with or without Inc./Ltd./etc.)
      - introduces a technical tool/skill not in the original bullet or verified profile
    """
    orig = (original or "").strip()
    rew = (rewritten or "").strip()
    if not rew:
        return False, "empty rewrite"
    if rew.lower().rstrip(".") == orig.lower().rstrip("."):
        return False, "unchanged"

    orig_words = orig.split()
    rew_words = rew.split()
    if len(rew_words) > max(36, int(len(orig_words) * 1.65) + 4):
        return False, f"too verbose ({len(rew_words)} words)"

    # 1. Numbers check (must preserve exact metrics — zero invented, zero dropped)
    orig_nums = _extract_numbers(orig)
    rew_nums = _extract_numbers(rew)
    invented_nums = rew_nums - orig_nums
    dropped_nums = orig_nums - rew_nums
    if invented_nums:
        return False, f"invented number(s): {', '.join(sorted(invented_nums))}"
    if dropped_nums:
        return False, f"dropped number(s): {', '.join(sorted(dropped_nums))}"

    # 2. Target company check
    rew_low = rew.lower()
    comp_raw = (company or "").strip().lower()
    comp_core = _normalize_company_name(company)
    for variant in {comp_raw, comp_core}:
        if variant and len(variant) >= 3 and re.search(rf"\b{re.escape(variant)}\b", rew_low):
            return False, f"mentions target company '{company}'"

    # 3. Skill/tool check (only allow skills already in original bullet OR verified profile)
    orig_skills = {s.lower() for s in extract_skills_from_text(orig)}
    rew_skills = {s.lower() for s in extract_skills_from_text(rew)}
    allowed_all = orig_skills | {s.lower() for s in allowed_skills}
    invented_skills = sorted(rew_skills - allowed_all)
    if invented_skills:
        return False, f"unverified tool/skill: {', '.join(invented_skills)}"

    return True, "verified"


def _deterministic_tighten_bullet(original: str) -> str:
    """Fallback polish when LLM is offline: remove weak openers cleanly."""
    cleaned = re.sub(r"^[•\-\*]\s*", "", (original or "").strip())
    if _WEAK_OPENERS_RE.match(cleaned):
        cleaned = _WEAK_OPENERS_RE.sub("", cleaned).strip()
        if cleaned:
            cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned


async def _call_llm(prompt: str, model: str = "") -> tuple[str, str]:
    """Call OpenAI-compatible API if LLM_API_KEY is configured, else local Ollama."""
    api_key = os.getenv("LLM_API_KEY", "").strip()
    api_base = os.getenv("LLM_BASE_URL", "").strip().rstrip("/")
    api_model = model or os.getenv("LLM_MODEL", "").strip()

    if api_key and api_base and api_model:
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{api_base}/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={
                        "model": api_model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.2,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                text = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
                return text, f"api:{api_model}"
        except Exception:
            pass

    # Local Ollama (default)
    status = await check_ollama()
    chosen_model = model or OLLAMA_MODEL or status.get("default_model", "")
    if not status["available"] or not chosen_model:
        return "", "offline"
    try:
        async with httpx.AsyncClient(timeout=35.0) as client:
            resp = await client.post(
                f"{OLLAMA_BASE_URL}/api/generate",
                json={
                    "model": chosen_model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0.2},
                },
            )
            resp.raise_for_status()
            text = (resp.json().get("response") or "").strip()
            return text, f"ollama:{chosen_model}"
    except Exception:
        return "", "offline"


def _clean_llm_line(text: str) -> str:
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    if not lines:
        return ""
    line = lines[0]
    line = re.sub(r"^(?:rewritten(?:\s+bullet)?\s*:|bullet\s*:|[-•\*]\s*)", "", line, flags=re.IGNORECASE).strip()
    return line.strip('"\'')


async def rewrite_single_bullet(
    *,
    original: str,
    job: dict[str, Any],
    allowed_skills: set[str],
    model: str = "",
) -> dict[str, Any]:
    jd_keywords = ", ".join((job.get("matched_skills") or [])[:8])
    prompt = (
        "Rewrite this ONE resume bullet so it is tighter, starts with a strong action verb, "
        "and mirrors relevant keywords from the target job.\n"
        "STRICT RULES:\n"
        "- Keep EVERY number/metric EXACTLY the same. Do NOT invent new numbers.\n"
        "- Do NOT add tools, frameworks, or skills that are not in ORIGINAL or VERIFIED SKILLS.\n"
        "- Do NOT mention the target company name.\n"
        "- Max 24 words. Output ONLY the single rewritten bullet line.\n\n"
        f"TARGET JOB TITLE: {job.get('title', '')}\n"
        f"RELEVANT JD SKILLS: {jd_keywords}\n"
        f"VERIFIED SKILLS: {', '.join(sorted(allowed_skills)[:18])}\n"
        f"ORIGINAL: {original}\n"
        "REWRITTEN:"
    )
    raw, provider = await _call_llm(prompt, model=model)
    candidate = _clean_llm_line(raw)
    if provider == "offline" or not candidate:
        fallback = _deterministic_tighten_bullet(original)
        ok, reason = verify_bullet_rewrite(original, fallback, allowed_skills, company=str(job.get("company", "")))
        return {
            "original": original,
            "rewritten": fallback if ok else original,
            "status": "rewritten" if ok else "kept_original",
            "reason": "weak opener tightened (LLM offline)" if ok else "LLM offline — kept original",
            "provider": provider,
        }

    ok, reason = verify_bullet_rewrite(original, candidate, allowed_skills, company=str(job.get("company", "")))
    if ok:
        return {
            "original": original,
            "rewritten": candidate,
            "status": "rewritten",
            "reason": f"verified ({provider})",
            "provider": provider,
        }
    return {
        "original": original,
        "rewritten": original,
        "status": "rejected",
        "reason": f"guard rejected rewrite: {reason}",
        "rejected_candidate": candidate,
        "provider": provider,
    }


async def rewrite_selected_bullets(
    *,
    job: dict[str, Any],
    profile: dict[str, Any],
    selected_experience: list[dict[str, Any]],
    selected_projects: list[dict[str, Any]],
    select_project_bullets_fn: Any,
    model: str = "",
) -> dict[str, Any]:
    allowed_skills = set(flatten_skills(profile)) | set(job.get("matched_skills") or [])
    results: list[dict[str, Any]] = []
    provider_used = ""

    for e_idx, exp in enumerate(selected_experience):
        for b_idx, raw_b in enumerate((exp.get("bullets") or [])[:3]):
            txt = str(raw_b.get("text", "") if isinstance(raw_b, dict) else raw_b).strip()
            if not txt:
                continue
            r = await rewrite_single_bullet(original=txt, job=job, allowed_skills=allowed_skills, model=model)
            provider_used = r.get("provider") or provider_used
            results.append({
                "key": f"exp:{exp.get('company', e_idx)}:{b_idx}",
                "section": "experience",
                "label": f"{exp.get('role', '')} — {exp.get('company', '')}",
                **r,
            })

    for p_idx, proj in enumerate(selected_projects):
        bullets = select_project_bullets_fn(proj, job, limit=3)
        for b_idx, txt in enumerate(bullets):
            r = await rewrite_single_bullet(original=txt, job=job, allowed_skills=allowed_skills, model=model)
            provider_used = r.get("provider") or provider_used
            results.append({
                "key": f"proj:{proj.get('name', p_idx)}:{b_idx}",
                "section": "project",
                "label": str(proj.get("name", f"Project {p_idx}")).split("–")[0].strip(),
                **r,
            })

    return {
        "provider": provider_used or "offline",
        "rewritten_count": sum(1 for x in results if x["status"] == "rewritten"),
        "rejected_count": sum(1 for x in results if x["status"] == "rejected"),
        "items": results,
    }
