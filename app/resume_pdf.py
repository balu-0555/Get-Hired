from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.config import EXPORTS_DIR, ensure_dirs

ACCENT = colors.HexColor("#1e3a8a")
DARK = colors.HexColor("#0f172a")
BODY = colors.HexColor("#1e293b")
MUTED = colors.HexColor("#475569")
RULE = colors.HexColor("#cbd5e1")

CATEGORY_LABELS: dict[str, str] = {
    "languages": "Languages",
    "qa_and_testing": "Testing & QA",
    "cybersecurity_and_networking": "Security & Networking",
    "ai_and_data_engineering": "Data & AI Engineering",
    "frameworks_and_apis": "Frameworks & APIs",
    "databases_and_cloud": "Databases & Cloud",
    "databases_and_tools": "Databases & Tools",
    "frameworks": "Frameworks",
    "data_and_ai": "Data & AI",
    "fundamentals": "Fundamentals",
    "office_and_productivity": "Tools & Productivity",
    "ai_dev_tools": "AI Dev Tools",
}

THEME_KEYWORDS: dict[str, list[str]] = {
    "testing": ["test", "qa", "playwright", "selenium", "pytest", "automation", "regression", "e2e", "bug", "defect", "quality", "ci/cd"],
    "security": ["security", "soc", "vapt", "siem", "vulnerability", "nmap", "wireshark", "burp", "owasp", "threat", "honeypot", "firewall", "ssrf", "tls", "dns", "incident"],
    "data": ["data", "sql", "pipeline", "etl", "elt", "kafka", "spark", "pyspark", "airflow", "bigquery", "pandas", "analytics", "ml", "ai", "model", "warehouse"],
    "backend": ["backend", "api", "fastapi", "node", "express", "rest", "postgresql", "database", "server", "python", "java", "spring", "docker", "microservices"],
    "support": ["support", "troubleshoot", "ticket", "client", "erp", "issue", "incident", "documentation", "onboarding", "windows", "linux", "tcp/ip", "office"],
}

JD_KEYWORD_STOPWORDS = {
    "with", "real", "for", "and", "the", "from", "that", "this", "using", "into",
    "your", "will", "have", "been", "more", "such", "also", "than", "very", "like",
    "work", "time", "well", "good", "team", "role", "over", "most", "some", "each",
    "both", "only", "just", "need", "able", "make", "used", "base", "based", "layer",
    "self", "end", "high", "low", "new", "all", "are", "was", "were", "can", "our",
    "you", "its", "not", "but", "per", "via", "about", "after", "before", "under",
    "while", "where", "when", "which", "who", "what", "build", "built", "develop",
    "center", "command", "market", "serving", "suite", "walkthrough", "domain",
}


def _safe_filename(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", text.strip())
    return cleaned.strip("_")[:50] or "resume"


def _short_url(url: str) -> str:
    u = str(url or "").strip()
    u = re.sub(r"^https?://(www\.)?", "", u)
    return u.rstrip("/")


def _never_set(profile: dict[str, Any]) -> set[str]:
    return {str(s).strip().lower() for s in (profile.get("never_on_resumes") or []) if str(s).strip()}


def _core_list(profile: dict[str, Any]) -> list[str]:
    never = _never_set(profile)
    out: list[str] = []
    seen: set[str] = set()
    for s in profile.get("core_skills") or []:
        t = str(s).strip()
        tl = t.lower()
        if t and tl not in never and tl not in seen:
            out.append(t)
            seen.add(tl)
    return out


def choose_track_for_job(job: dict[str, Any], profile: dict[str, Any]) -> str:
    """Dynamically choose the best role track from job title AND full JD (no fixed default)."""
    tracks = profile.get("role_tracks") or []
    if not tracks:
        return ""
    title_low = str(job.get("title") or "").lower()
    desc_low = str(job.get("description") or "").lower()
    jd_skills_low = {
        str(s).lower() for s in [*(job.get("matched_skills") or []), *(job.get("missing_skills") or [])]
    }
    best_id = str(tracks[0].get("id") or "")
    best_score = -1.0

    for tr in tracks:
        t_id = str(tr.get("id") or "")
        kws = [str(k).lower() for k in (tr.get("title_keywords") or [])]
        core = [str(c).lower() for c in (tr.get("core_skills") or [])]
        title_hits = sum(1 for k in kws if k and k in title_low)
        desc_hits = sum(1 for k in kws if k and k in desc_low)
        skill_hits = sum(1 for c in core if c in jd_skills_low)
        score = title_hits * 4.0 + desc_hits * 0.8 + skill_hits * 1.5
        if score > best_score:
            best_score = score
            best_id = t_id
    return best_id


def _pick_track(profile: dict[str, Any], track_id: str) -> dict[str, Any]:
    for track in profile.get("role_tracks") or []:
        if track.get("id") == track_id:
            return track
    tracks = profile.get("role_tracks") or []
    return tracks[0] if tracks else {}


def clean_job_headline(title: str) -> str:
    t = re.sub(r"\s*\([^)]*\)", "", str(title or "")).strip()
    t = re.sub(
        r"\s*[-–|]\s*(?:freshers?|intern(?:ship)?|remote|hybrid|pune|hyderabad|bengaluru|india).*$",
        "",
        t,
        flags=re.IGNORECASE,
    ).strip()
    if t and t == t.lower():
        t = t.title()
    return t or "Software Engineer"


def detect_jd_themes(job: dict[str, Any]) -> dict[str, int]:
    hay = f"{job.get('title', '')} {job.get('description', '')}".lower()
    scores: dict[str, int] = {}
    for theme, kws in THEME_KEYWORDS.items():
        scores[theme] = sum(1 for kw in kws if kw in hay)
    return scores


def select_best_bullets(project: dict[str, Any], job: dict[str, Any], limit: int = 2) -> list[str]:
    """Pick the best `limit` approved one-line bullets per project by JD theme overlap.
    Supports both plain strings and {'text': '...', 'themes': ['testing', ...]}.
    Never modifies facts or invents numbers.
    """
    raw_bullets = project.get("bullets") or []
    if not raw_bullets:
        return []
    jd_themes = detect_jd_themes(job)
    jd_words = {
        w for w in re.findall(r"[a-z0-9+#]{3,}", f"{job.get('title', '')} {job.get('description', '')}".lower())
        if w not in JD_KEYWORD_STOPWORDS
    }

    scored: list[tuple[tuple[int, int, int], str]] = []
    for idx, b in enumerate(raw_bullets):
        if isinstance(b, dict):
            text = str(b.get("text") or "").strip()
            themes = [str(t).lower() for t in (b.get("themes") or [])]
        else:
            text = str(b).strip()
            themes = []
        if not text:
            continue
        theme_score = sum(jd_themes.get(t, 0) for t in themes)
        b_words = {w for w in re.findall(r"[a-z0-9+#]{3,}", text.lower()) if w not in JD_KEYWORD_STOPWORDS}
        lex_score = len(b_words & jd_words)
        scored.append(((theme_score, lex_score, -idx), text))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [text for _, text in scored[:limit]]


def build_default_skill_lines(
    profile: dict[str, Any],
    matched_skills: list[str],
    track: dict[str, Any],
    extra_skills: list[str] | None = None,
    selected_item_skills: list[str] | None = None,
    max_per_group: int = 8,
    max_groups: int = 4,
) -> list[dict[str, str]]:
    """Skills = core skills + JD matches + every skill used in selected items.
    Grouped by category, max 4 lines. Strictly excludes `never_on_resumes`.
    Never returns empty if the user has any skill available.
    """
    skills_block = profile.get("skills") or {}
    never = _never_set(profile)
    core_skills = _core_list(profile)
    core_low = {s.lower() for s in core_skills}
    item_skills_clean = [
        str(s).strip() for s in (selected_item_skills or [])
        if str(s).strip() and str(s).strip().lower() not in never
    ]
    allowed_low = (
        {str(s).strip().lower() for s in matched_skills if str(s).strip()}
        | {str(s).strip().lower() for s in (extra_skills or []) if str(s).strip()}
        | {s.lower() for s in item_skills_clean}
        | core_low
    ) - never

    lines: list[dict[str, str]] = []
    used: set[str] = set()

    # Core skills shown FIRST on every resume
    if core_skills:
        lines.append({"label": "Core Skills", "items": ", ".join(core_skills[:max_per_group])})
        used.update(s.lower() for s in core_skills[:max_per_group])

    # Remaining lines: ONLY category skills present in allowed_low (JD matched / extra / selected items / core)
    ordered_keys = [k for k in skills_block.keys() if k != "confirmed_extra"]
    def _cat_hits(k: str) -> int:
        raw = skills_block.get(k)
        if not isinstance(raw, list):
            return 0
        return sum(1 for s in raw if str(s).strip().lower() in allowed_low and str(s).strip().lower() not in used)

    ordered_keys.sort(key=_cat_hits, reverse=True)

    for key in ordered_keys:
        if len(lines) >= max_groups:
            break
        raw_items = skills_block.get(key)
        if not isinstance(raw_items, list) or not raw_items:
            continue
        picked: list[str] = []
        for s in raw_items:
            t = str(s).strip()
            tl = t.lower()
            if tl in never or tl in used or tl not in allowed_low:
                continue
            picked.append(t)
            used.add(tl)
            if len(picked) >= max_per_group:
                break
        if picked:
            label = CATEGORY_LABELS.get(key, key.replace("_", " ").title())
            lines.append({"label": label, "items": ", ".join(picked)})

    # Ensure every skill used in selected items & user-confirmed extras appears cleanly
    leftover_pool = [*(extra_skills or []), *item_skills_clean]
    leftover_extras: list[str] = []
    for raw_s in leftover_pool:
        t = str(raw_s).strip()
        tl = t.lower()
        if t and tl not in never and tl not in used:
            leftover_extras.append(t)
            used.add(tl)
    if leftover_extras:
        if len(lines) < max_groups:
            lines.append({"label": "Applied Skills", "items": ", ".join(leftover_extras[:max_per_group])})
        elif lines:
            lines[-1]["items"] = lines[-1]["items"] + ", " + ", ".join(leftover_extras[:4])

    # Fallback: never leave Technical Skills empty if profile has any skills
    if not lines:
        fallback_skills: list[str] = []
        for vals in skills_block.values():
            if isinstance(vals, list):
                for s in vals:
                    t = str(s).strip()
                    if t and t.lower() not in never and t.lower() not in used:
                        fallback_skills.append(t)
                        used.add(t.lower())
                        if len(fallback_skills) >= max_per_group:
                            break
            if len(fallback_skills) >= max_per_group:
                break
        if fallback_skills:
            lines.append({"label": "Technical Skills", "items": ", ".join(fallback_skills)})

    return lines[:max_groups]


def _score_and_explain_item(
    item: dict[str, Any],
    track_id: str,
    matched_low: set[str],
    jd_text: str,
) -> tuple[tuple[int, int, int], str]:
    jd_words = {
        w for w in re.findall(r"[a-z0-9+#]{3,}", (jd_text or "").lower())
        if w not in JD_KEYWORD_STOPWORDS
    }
    generic = {"sql", "git", "github", "python", "linux", "windows", "html", "css"}

    tracks = item.get("tracks") or []
    in_track = 1 if (not tracks or (track_id and track_id in tracks)) else 0
    tech_list = [str(t) for t in item.get("tech", [])]
    matched_tech = [t for t in tech_list if t.lower() in matched_low]
    specific_overlap = len([t for t in matched_tech if t.lower() not in generic])
    name_words = {
        w for w in re.findall(r"[a-z0-9]{4,}", f"{item.get('name', '')} {item.get('role', '')}".lower())
        if w not in JD_KEYWORD_STOPWORDS
    }
    jd_title_hits = sorted(name_words & jd_words)

    parts: list[str] = []
    if track_id and track_id in tracks:
        parts.append(f"track: {track_id}")
    if matched_tech:
        parts.append(f"skills: {', '.join(matched_tech[:4])}")
    if jd_title_hits:
        parts.append(f"JD keywords: {', '.join(jd_title_hits[:3])}")
    reason = " • ".join(parts) if parts else "no direct JD overlap"
    return (in_track, specific_overlap * 2 + len(jd_title_hits), len(matched_tech)), reason


def _rank_items_with_reasons(
    items: list[dict[str, Any]],
    track_id: str,
    matched_low: set[str],
    jd_text: str,
) -> list[tuple[int, str]]:
    scored = []
    for idx, item in enumerate(items):
        score, reason = _score_and_explain_item(item, track_id, matched_low, jd_text)
        scored.append((score, idx, reason))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [(idx, reason) for _, idx, reason in scored]


def _select_cert_indices(
    profile: dict[str, Any],
    track_id: str,
    jd_text: str = "",
    matched_low: set[str] | None = None,
    limit: int = 3,
) -> list[int]:
    """Rank certificates by JD relevance (track match + skill/keyword overlap) and OMIT irrelevant ones."""
    raw_certs = profile.get("certifications") or []
    jd_words = {
        w for w in re.findall(r"[a-z0-9+#]{3,}", (jd_text or "").lower())
        if w not in JD_KEYWORD_STOPWORDS
    }
    m_low = matched_low or set()
    scored: list[tuple[int, int]] = []
    for idx, c in enumerate(raw_certs):
        if isinstance(c, dict):
            name = str(c.get("name") or "")
            tracks = [str(t).lower() for t in (c.get("tracks") or [])]
        else:
            name = str(c or "")
            tracks = []
        if not name.strip():
            continue
        score = 0
        if track_id and track_id.lower() in tracks:
            score += 3
        name_words = {w for w in re.findall(r"[a-z0-9+#]{3,}", name.lower()) if w not in JD_KEYWORD_STOPWORDS}
        score += len(name_words & jd_words) * 2
        if any(sk in name.lower() for sk in m_low if len(sk) >= 3):
            score += 2
        if score > 0:
            scored.append((score, idx))
    scored.sort(key=lambda x: (x[0], -x[1]), reverse=True)
    return [idx for _, idx in scored[:limit]]


def build_tailoring_draft(
    job: dict[str, Any],
    profile: dict[str, Any],
    track_id: str = "",
    extra_skills: list[str] | None = None,
) -> dict[str, Any]:
    """Build an editable tailoring plan for the full-page Resume Studio."""
    effective_track_id = track_id or choose_track_for_job(job, profile)
    track = _pick_track(profile, effective_track_id)
    matched = job.get("matched_skills") or []
    never = _never_set(profile)
    matched_low = ({s.lower() for s in matched} | {
        str(s).strip().lower() for s in (extra_skills or []) if str(s).strip()
    }) - never
    jd_text = f"{job.get('title', '')} {job.get('description', '')}"
    headline = clean_job_headline(job.get("title", ""))

    exp_list = profile.get("experience") or []
    ranked_exp = _rank_items_with_reasons(exp_list, effective_track_id, matched_low, jd_text)
    exp_reasons = {idx: r for idx, r in ranked_exp}
    selected_exp_indices = [
        idx for idx, _r in ranked_exp[:2]
        if (not exp_list[idx].get("tracks") or effective_track_id in exp_list[idx].get("tracks", []))
    ]
    if not selected_exp_indices and ranked_exp:
        selected_exp_indices = [ranked_exp[0][0]]

    # Rank projects by JD relevance and omit irrelevant ones (keep top 1 only if zero match)
    proj_list = profile.get("projects") or []
    ranked_proj = _rank_items_with_reasons(proj_list, effective_track_id, matched_low, jd_text)
    proj_reasons = {idx: r for idx, r in ranked_proj}
    relevant_proj_indices = [
        idx for idx, r in ranked_proj[:3] if r != "no direct JD overlap"
    ]
    selected_proj_indices = relevant_proj_indices if relevant_proj_indices else [idx for idx, _r in ranked_proj[:1]]

    # Collect EVERY skill used in selected items so the Skills section stays grounded in the PDF
    selected_item_skills: list[str] = []
    for ei in selected_exp_indices:
        for sk in (exp_list[ei].get("tech") or []):
            selected_item_skills.append(str(sk))
    for pi in selected_proj_indices:
        for sk in (proj_list[pi].get("tech") or []):
            selected_item_skills.append(str(sk))

    selected_cert_indices = _select_cert_indices(
        profile, effective_track_id, jd_text=jd_text, matched_low=matched_low, limit=3
    )
    skill_lines = build_default_skill_lines(
        profile,
        matched,
        track,
        extra_skills=extra_skills,
        selected_item_skills=selected_item_skills,
    )

    return {
        "track_id": effective_track_id,
        "track_name": str(track.get("name") or effective_track_id),
        "headline": headline,
        "summary": "",
        "skill_lines": skill_lines,
        "selected_experience": selected_exp_indices,
        "selected_projects": selected_proj_indices,
        "selected_certifications": selected_cert_indices,
        "experience_reasons": exp_reasons,
        "project_reasons": proj_reasons,
    }


def _right_aligned_row(
    left_html: str,
    right_html: str,
    left_style: ParagraphStyle,
    right_style: ParagraphStyle,
    content_width: float,
    right_ratio: float = 0.28,
) -> Table:
    tbl = Table(
        [[Paragraph(left_html, left_style), Paragraph(right_html, right_style)]],
        colWidths=[content_width * (1.0 - right_ratio), content_width * right_ratio],
    )
    tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0.5),
            ]
        )
    )
    return tbl


def generate_tailored_pdf(
    job: dict[str, Any],
    profile: dict[str, Any],
    track_id: str = "",
    extra_skills: list[str] | None = None,
    overrides: dict[str, Any] | None = None,
) -> Path:
    """Generate a crisp, role-specific 1-page ATS PDF strictly from verified + user-confirmed facts."""
    ensure_dirs()
    identity = profile.get("identity") or {}
    draft = build_tailoring_draft(job, profile, track_id=track_id, extra_skills=extra_skills)
    ov = overrides or {}
    never = _never_set(profile)

    headline = str(ov.get("headline") or draft["headline"]).strip()
    summary_text = str(ov.get("summary") or "").strip()

    raw_skill_lines = ov.get("skill_lines") if isinstance(ov.get("skill_lines"), list) else draft["skill_lines"]
    # Always enforce never_on_resumes filter & max 4 lines on final PDF!
    skill_lines: list[dict[str, str]] = []
    for sl in raw_skill_lines:
        if not isinstance(sl, dict):
            continue
        lbl = str(sl.get("label") or "Skills").strip()
        if lbl.lower() == "additional skills":
            continue
        filtered_items = [
            it.strip() for it in str(sl.get("items") or "").split(",")
            if it.strip() and it.strip().lower() not in never
        ]
        if filtered_items:
            skill_lines.append({"label": lbl, "items": ", ".join(filtered_items)})
        if len(skill_lines) >= 4:
            break

    exp_list = profile.get("experience") or []
    sel_exp = ov.get("selected_experience") if isinstance(ov.get("selected_experience"), list) else draft["selected_experience"]
    chosen_exp = [exp_list[i] for i in sel_exp if isinstance(i, int) and 0 <= i < len(exp_list)]

    proj_list = profile.get("projects") or []
    sel_proj = ov.get("selected_projects") if isinstance(ov.get("selected_projects"), list) else draft["selected_projects"]
    chosen_proj = [proj_list[i] for i in sel_proj if isinstance(i, int) and 0 <= i < len(proj_list)]

    cert_list = profile.get("certifications") or []
    sel_cert = ov.get("selected_certifications") if isinstance(ov.get("selected_certifications"), list) else draft["selected_certifications"]
    chosen_certs: list[str] = []
    for i in sel_cert:
        if isinstance(i, int) and 0 <= i < len(cert_list):
            item = cert_list[i]
            chosen_certs.append(str(item.get("name", "")) if isinstance(item, dict) else str(item))

    filename = f"{_safe_filename(job.get('company', 'company'))}_{_safe_filename(job.get('title', 'role'))}_j{job.get('id', 0)}.pdf"
    out_path = EXPORTS_DIR / filename

    left_margin = 0.48 * inch
    right_margin = 0.48 * inch
    content_width = A4[0] - left_margin - right_margin

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=left_margin,
        rightMargin=right_margin,
        topMargin=0.38 * inch,
        bottomMargin=0.34 * inch,
        title=f"{identity.get('full_name', 'Resume')} - {headline}",
    )

    template_name = str(ov.get("template") or "executive").lower()
    if template_name == "minimal":
        accent_color = colors.HexColor("#111827")
        header_align = 0
    else:
        accent_color = ACCENT
        header_align = 1

    styles = getSampleStyleSheet()
    name_style = ParagraphStyle(
        "Name", parent=styles["Heading1"], fontSize=18.5, leading=21.5, spaceAfter=1.5,
        textColor=DARK, fontName="Helvetica-Bold", alignment=header_align,
    )
    headline_style = ParagraphStyle(
        "Headline", parent=styles["Normal"], fontSize=9.5, leading=11.5, spaceAfter=2,
        textColor=accent_color, fontName="Helvetica-Bold", alignment=header_align,
    )
    meta_style = ParagraphStyle(
        "Meta", parent=styles["Normal"], fontSize=8.0, leading=10.5, spaceAfter=4,
        textColor=MUTED, alignment=header_align,
    )
    section_style = ParagraphStyle(
        "Section", parent=styles["Heading2"], fontSize=9.1, leading=11.0, spaceBefore=8.5,
        spaceAfter=1.5, textColor=accent_color, fontName="Helvetica-Bold",
    )
    body_style = ParagraphStyle(
        "Body", parent=styles["Normal"], fontSize=8.4, leading=11.2, spaceAfter=2,
        textColor=BODY,
    )
    left_head = ParagraphStyle(
        "LeftHead", parent=styles["Normal"], fontSize=8.8, leading=11.0,
        fontName="Helvetica-Bold", textColor=DARK,
    )
    right_head = ParagraphStyle(
        "RightHead", parent=styles["Normal"], fontSize=8.1, leading=10.8,
        textColor=MUTED, alignment=2,
    )
    tech_line_style = ParagraphStyle(
        "TechLine", parent=styles["Normal"], fontSize=7.9, leading=10.0, spaceAfter=1.2,
        textColor=MUTED, fontName="Helvetica-Oblique",
    )
    bullet_style = ParagraphStyle(
        "Bullet", parent=styles["Normal"], fontSize=8.2, leading=10.9, leftIndent=11,
        bulletIndent=3, spaceAfter=1.2, textColor=BODY,
    )

    bullet_overrides = ov.get("bullet_overrides") if isinstance(ov.get("bullet_overrides"), dict) else {}

    def _resolve_bullets(raw_bullets: list[str], prefix: str, limit: int) -> list[str]:
        out: list[str] = []
        for idx, txt in enumerate(raw_bullets[:limit]):
            key = f"{prefix}:{idx}"
            val = str(bullet_overrides.get(key) or txt).strip()
            if val:
                out.append(val)
        return out

    # Primary renderer: modern HTML/CSS -> Playwright A4 PDF (same approach as Resume-Matcher & career-ops).
    # Falls back cleanly to ReportLab if Playwright/Chromium is unavailable (e.g. minimal CI container).
    html_template = "minimal" if template_name == "minimal" else "modern"
    use_playwright = ov.get("renderer") != "reportlab"
    if use_playwright:
        try:
            from app.resume_html import render_html_to_pdf_playwright, render_resume_html

            education = profile.get("education") or []
            for bullet_limit, densities in ((3, ("normal", "compact")), (2, ("normal", "compact", "tight"))):
                if bullet_limit == 3 and not (
                    any(len(p.get("bullets") or []) >= 3 for p in chosen_proj)
                    or any(len(e.get("bullets") or []) >= 3 for e in chosen_exp)
                ):
                    continue
                exp_render = []
                for exp in chosen_exp:
                    raw_eb = [str(b.get("text", "") if isinstance(b, dict) else b).strip() for b in (exp.get("bullets") or [])]
                    exp_render.append({
                        **exp,
                        "_resolved_bullets": _resolve_bullets(raw_eb, f"exp:{exp.get('company', '')}", bullet_limit),
                    })
                proj_render = []
                for proj in chosen_proj:
                    raw_pb = select_best_bullets(proj, job, limit=bullet_limit)
                    proj_render.append({
                        **proj,
                        "_resolved_bullets": _resolve_bullets(raw_pb, f"proj:{proj.get('name', '')}", bullet_limit),
                    })
                for density in densities:
                    html_doc = render_resume_html(
                        identity=identity,
                        headline=headline,
                        summary_text=summary_text,
                        skill_lines=skill_lines,
                        chosen_exp=exp_render,
                        chosen_proj=proj_render,
                        education=education,
                        chosen_certs=chosen_certs,
                        never_set=never,
                        template=html_template,
                        density=density,
                    )
                    pages = render_html_to_pdf_playwright(html_doc, out_path)
                    if pages <= 1:
                        return out_path
            return out_path
        except Exception:
            pass

    def _build_with_bullet_limit(bullet_limit: int) -> int:
        doc = SimpleDocTemplate(
            str(out_path),
            pagesize=A4,
            leftMargin=left_margin,
            rightMargin=right_margin,
            topMargin=0.38 * inch,
            bottomMargin=0.34 * inch,
            title=f"{identity.get('full_name', 'Resume')} - {headline}",
        )
        story: list[Any] = []
        story.append(Paragraph(escape(str(identity.get("full_name", "Your Name"))), name_style))
        if headline:
            story.append(Paragraph(escape(headline), headline_style))

        contact_parts = [identity.get("location", ""), identity.get("phone", ""), identity.get("email", "")]
        link_parts = [_short_url(identity.get("linkedin", "")), _short_url(identity.get("github", ""))]
        contact_line = "  |  ".join(escape(str(p).strip()) for p in contact_parts if str(p).strip())
        link_line = "  |  ".join(escape(str(p).strip()) for p in link_parts if str(p).strip())
        if contact_line:
            story.append(Paragraph(contact_line, ParagraphStyle("MetaTight", parent=meta_style, spaceAfter=1)))
        if link_line:
            story.append(Paragraph(link_line, meta_style))

        def add_section(title: str) -> None:
            story.append(Paragraph(escape(title.upper()), section_style))
            story.append(HRFlowable(width="100%", thickness=0.9, color=accent_color, spaceAfter=3.5))

        if summary_text:
            add_section("Summary")
            story.append(Paragraph(escape(summary_text), body_style))

        if skill_lines:
            add_section("Technical Skills")
            for sl in skill_lines:
                story.append(Paragraph(f"<b>{escape(sl['label'])}:</b> {escape(sl['items'])}", body_style))

        if chosen_exp:
            add_section("Experience")
            for exp in chosen_exp:
                left = f"{escape(str(exp.get('role', '')))} — <font color='#475569'>{escape(str(exp.get('company', '')))}</font>"
                right = escape(str(exp.get("duration", "")))
                story.append(_right_aligned_row(left, right, left_head, right_head, content_width, right_ratio=0.28))
                for bullet in exp.get("bullets", [])[:bullet_limit]:
                    b_txt = str(bullet.get("text", "") if isinstance(bullet, dict) else bullet).strip()
                    if b_txt:
                        story.append(Paragraph(f"• {escape(b_txt)}", bullet_style))

        if chosen_proj:
            add_section("Projects")
            for proj in chosen_proj:
                left = escape(str(proj.get("name", "Project")))
                short_link = _short_url(str(proj.get("link", "")))
                right = f"<a href='{escape(str(proj.get('link', '')))}' color='#1e3a8a'>{escape(short_link)}</a>" if short_link else ""
                story.append(_right_aligned_row(left, right, left_head, right_head, content_width, right_ratio=0.40))
                tech = ", ".join(str(t) for t in proj.get("tech", [])[:7] if str(t).strip().lower() not in never)
                if tech:
                    story.append(Paragraph(escape(tech), tech_line_style))
                for b_txt in select_best_bullets(proj, job, limit=bullet_limit):
                    story.append(Paragraph(f"• {escape(b_txt)}", bullet_style))

        education = profile.get("education") or []
        if education:
            add_section("Education")
            for edu in education[:2]:
                left = f"{escape(str(edu.get('degree', '')))} — <font color='#475569'>{escape(str(edu.get('institution', '')))}</font>"
                right = escape(" | ".join(p for p in [str(edu.get("year", "")).strip(), str(edu.get("score", "")).strip()] if p))
                story.append(_right_aligned_row(left, right, left_head, right_head, content_width, right_ratio=0.36))

        if chosen_certs:
            add_section("Certifications")
            for c in chosen_certs:
                if c.strip():
                    story.append(Paragraph(f"• {escape(c.strip())}", bullet_style))

        story.append(Spacer(1, 2))
        doc.build(story)
        try:
            from pypdf import PdfReader
            return len(PdfReader(str(out_path)).pages)
        except Exception:
            return 1

    # Try filling spare page space with a 3rd approved bullet per item if it stays strictly 1 page!
    has_third_bullet = any(len(p.get("bullets") or []) >= 3 for p in chosen_proj) or any(
        len(e.get("bullets") or []) >= 3 for e in chosen_exp
    )
    if has_third_bullet:
        pages_3 = _build_with_bullet_limit(3)
        if pages_3 <= 1:
            return out_path
    _build_with_bullet_limit(2)
    return out_path
