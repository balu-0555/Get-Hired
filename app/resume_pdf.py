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
from app.profile import flatten_skills

ACCENT = colors.HexColor("#1e3a8a")   # Deep executive navy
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
    "confirmed_extra": "Additional Skills",
}


def _safe_filename(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", text.strip())
    return cleaned.strip("_")[:50] or "resume"


def _short_url(url: str) -> str:
    u = str(url or "").strip()
    u = re.sub(r"^https?://(www\.)?", "", u)
    return u.rstrip("/")


def _pick_track(profile: dict[str, Any], track_id: str) -> dict[str, Any]:
    for track in profile.get("role_tracks") or []:
        if track.get("id") == track_id:
            return track
    tracks = profile.get("role_tracks") or []
    return tracks[0] if tracks else {}


def clean_job_headline(title: str) -> str:
    """Turn a raw JD title like 'support engineer (freshers)' into a clean resume headline."""
    t = re.sub(r"\s*\([^)]*\)", "", str(title or "")).strip()
    t = re.sub(r"\s*[-–|]\s*(?:freshers?|intern(?:ship)?|remote|hybrid|pune|hyderabad|bengaluru|india).*$", "", t, flags=re.IGNORECASE).strip()
    if t and t == t.lower():
        t = t.title()
    return t or "Software Engineer"


def build_default_skill_lines(
    profile: dict[str, Any],
    matched_skills: list[str],
    track: dict[str, Any],
    extra_skills: list[str] | None = None,
    max_per_group: int = 8,
    max_groups: int = 4,
) -> list[dict[str, str]]:
    """Build standard ATS-friendly skill categories — NEVER 'Direct JD Match'."""
    skills_block = profile.get("skills") or {}
    matched_low = {s.lower() for s in matched_skills} | {
        str(s).strip().lower() for s in (extra_skills or []) if str(s).strip()
    }
    core_low = {str(s).lower() for s in track.get("core_skills", [])}
    track_id = str(track.get("id", ""))

    # Prioritize groups matching the target track
    track_group_priority: dict[str, list[str]] = {
        "qa": ["qa_and_testing", "languages", "databases_and_cloud", "frameworks_and_apis"],
        "cyber": ["cybersecurity_and_networking", "languages", "databases_and_cloud", "frameworks_and_apis"],
        "data_ai": ["ai_and_data_engineering", "languages", "frameworks_and_apis", "databases_and_cloud"],
        "fullstack": ["languages", "frameworks_and_apis", "databases_and_cloud", "qa_and_testing"],
    }
    order = track_group_priority.get(track_id, list(skills_block.keys()))
    remaining_keys = [k for k in skills_block.keys() if k not in order]
    base_ordered = [k for k in order if k in skills_block] + remaining_keys

    # Always bubble up any skill group that actually contains matched JD skills
    # (so e.g. 'Microsoft Office' and 'TCP/IP' appear first on a Desktop Support resume!)
    def _group_match_count(k: str) -> int:
        items = skills_block.get(k)
        if not isinstance(items, list):
            return 0
        return sum(1 for s in items if str(s).lower() in matched_low)

    ordered_keys = sorted(
        base_ordered,
        key=lambda k: (_group_match_count(k) > 0, _group_match_count(k)),
        reverse=True,
    )

    lines: list[dict[str, str]] = []
    used: set[str] = set()

    for key in ordered_keys:
        if len(lines) >= max_groups:
            break
        raw_items = skills_block.get(key)
        if not isinstance(raw_items, list) or not raw_items:
            continue
        # Matched skills first, then track core, then remaining in group
        tier1 = [str(s) for s in raw_items if str(s).lower() in matched_low]
        tier2 = [str(s) for s in raw_items if str(s).lower() not in matched_low and str(s).lower() in core_low]
        tier3 = [str(s) for s in raw_items if str(s).lower() not in matched_low and str(s).lower() not in core_low]
        picked: list[str] = []
        for item in tier1 + tier2 + tier3:
            if len(picked) >= max_per_group:
                break
            if item.lower() not in used:
                picked.append(item)
                used.add(item.lower())
        if picked:
            label = CATEGORY_LABELS.get(key, key.replace("_", " ").title())
            lines.append({"label": label, "items": ", ".join(picked)})

    # Ensure any user-confirmed extra skills appear cleanly under Additional/Relevant Skills
    extras_to_add = [
        str(s).strip()
        for s in (extra_skills or [])
        if str(s).strip() and str(s).strip().lower() not in used
    ]
    if extras_to_add:
        if lines:
            lines[-1]["items"] = lines[-1]["items"] + ", " + ", ".join(extras_to_add)
        else:
            lines.append({"label": "Skills", "items": ", ".join(extras_to_add)})

    return lines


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


def _score_and_explain_item(item: dict[str, Any], track_id: str, matched_low: set[str], jd_text: str) -> tuple[tuple[int, int, int], str]:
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


def _rank_items_with_reasons(items: list[dict[str, Any]], track_id: str, matched_low: set[str], jd_text: str) -> list[tuple[int, str]]:
    scored = []
    for idx, item in enumerate(items):
        score, reason = _score_and_explain_item(item, track_id, matched_low, jd_text)
        scored.append((score, idx, reason))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [(idx, reason) for _, idx, reason in scored]


def _select_cert_indices(profile: dict[str, Any], track_id: str, limit: int = 3) -> list[int]:
    raw_certs = profile.get("certifications") or []
    matched: list[int] = []
    others: list[int] = []
    for idx, c in enumerate(raw_certs):
        if isinstance(c, dict) and track_id and track_id in (c.get("tracks") or []):
            matched.append(idx)
        else:
            others.append(idx)
    return matched[:limit] if matched else others[:limit]


def build_tailoring_draft(
    job: dict[str, Any],
    profile: dict[str, Any],
    track_id: str = "",
    extra_skills: list[str] | None = None,
) -> dict[str, Any]:
    """Build an editable tailoring plan for the Interactive Resume Studio with selection reasons."""
    effective_track_id = track_id or job.get("best_track_id", "")
    track = _pick_track(profile, effective_track_id)
    matched = job.get("matched_skills") or []
    matched_low = {s.lower() for s in matched} | {
        str(s).strip().lower() for s in (extra_skills or []) if str(s).strip()
    }
    jd_text = f"{job.get('title', '')} {job.get('description', '')}"

    headline = clean_job_headline(job.get("title", ""))
    summary = str(track.get("summary_angle") or (profile.get("identity") or {}).get("summary") or "").strip()

    exp_list = profile.get("experience") or []
    ranked_exp = _rank_items_with_reasons(exp_list, effective_track_id, matched_low, jd_text)
    exp_reasons = {idx: r for idx, r in ranked_exp}
    selected_exp_indices = [
        idx for idx, _r in ranked_exp[:2]
        if (not exp_list[idx].get("tracks") or effective_track_id in exp_list[idx].get("tracks", []))
    ]
    if not selected_exp_indices and ranked_exp:
        selected_exp_indices = [ranked_exp[0][0]]

    proj_list = profile.get("projects") or []
    ranked_proj = _rank_items_with_reasons(proj_list, effective_track_id, matched_low, jd_text)
    proj_reasons = {idx: r for idx, r in ranked_proj}
    selected_proj_indices = [idx for idx, _r in ranked_proj[:3]]

    selected_cert_indices = _select_cert_indices(profile, effective_track_id, limit=3)
    skill_lines = build_default_skill_lines(profile, matched, track, extra_skills=extra_skills)

    return {
        "track_id": effective_track_id,
        "headline": headline,
        "summary": summary,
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
    """Generate a crisp, recruiter-grade 1-page ATS PDF with right-aligned dates & clean headers."""
    ensure_dirs()
    identity = profile.get("identity") or {}
    draft = build_tailoring_draft(job, profile, track_id=track_id, extra_skills=extra_skills)
    ov = overrides or {}

    headline = str(ov.get("headline") or draft["headline"]).strip()
    summary_text = str(ov.get("summary") or draft["summary"]).strip()
    skill_lines = ov.get("skill_lines") if isinstance(ov.get("skill_lines"), list) else draft["skill_lines"]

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
        header_align = 0  # left-aligned classic ATS
    else:
        accent_color = ACCENT
        header_align = 1  # centered executive navy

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

    story: list[Any] = []

    # Centered Executive Header with short non-wrapping links
    story.append(Paragraph(escape(str(identity.get("full_name", "Your Name"))), name_style))
    if headline:
        story.append(Paragraph(escape(headline), headline_style))

    contact_parts = [
        identity.get("location", ""),
        identity.get("phone", ""),
        identity.get("email", ""),
    ]
    link_parts = [
        _short_url(identity.get("linkedin", "")),
        _short_url(identity.get("github", "")),
    ]
    contact_line = "  |  ".join(escape(str(p).strip()) for p in contact_parts if str(p).strip())
    link_line = "  |  ".join(escape(str(p).strip()) for p in link_parts if str(p).strip())
    if contact_line:
        meta_tight = ParagraphStyle("MetaTight", parent=meta_style, spaceAfter=1)
        story.append(Paragraph(contact_line, meta_tight))
    if link_line:
        story.append(Paragraph(link_line, meta_style))

    def add_section(title: str) -> None:
        story.append(Paragraph(escape(title.upper()), section_style))
        story.append(HRFlowable(width="100%", thickness=0.9, color=accent_color, spaceAfter=3.5))

    # Summary
    if summary_text:
        add_section("Summary")
        story.append(Paragraph(escape(summary_text), body_style))

    # Categorized Technical Skills (clean ATS labels!)
    valid_skill_lines = [
        sl for sl in skill_lines if isinstance(sl, dict) and str(sl.get("items", "")).strip()
    ]
    if valid_skill_lines:
        add_section("Technical Skills")
        for sl in valid_skill_lines:
            lbl = str(sl.get("label") or "Skills").strip()
            items = str(sl.get("items") or "").strip()
            story.append(Paragraph(f"<b>{escape(lbl)}:</b> {escape(items)}", body_style))

    # Experience (with right-aligned dates)
    if chosen_exp:
        add_section("Experience")
        for exp in chosen_exp:
            left = f"{escape(str(exp.get('role', '')))} — <font color='#475569'>{escape(str(exp.get('company', '')))}</font>"
            right = escape(str(exp.get("duration", "")))
            story.append(_right_aligned_row(left, right, left_head, right_head, content_width, right_ratio=0.40))
            b_limit = 3 if len(chosen_exp) == 1 else 2
            for bullet in exp.get("bullets", [])[:b_limit]:
                story.append(Paragraph(f"• {escape(str(bullet))}", bullet_style))

    # Projects (with right-aligned short GitHub links)
    if chosen_proj:
        add_section("Projects")
        for proj in chosen_proj:
            left = escape(str(proj.get("name", "Project")))
            short_link = _short_url(str(proj.get("link", "")))
            right = f"<a href='{escape(str(proj.get('link', '')))}' color='#1e3a8a'>{escape(short_link)}</a>" if short_link else ""
            story.append(_right_aligned_row(left, right, left_head, right_head, content_width, right_ratio=0.40))
            tech = ", ".join(str(t) for t in proj.get("tech", [])[:7])
            if tech:
                story.append(Paragraph(escape(tech), tech_line_style))
            b_limit = 3 if len(chosen_proj) <= 2 else 2
            for bullet in proj.get("bullets", [])[:b_limit]:
                story.append(Paragraph(f"• {escape(str(bullet))}", bullet_style))

    # Education (with right-aligned year/score)
    education = profile.get("education") or []
    if education:
        add_section("Education")
        for edu in education[:2]:
            left = f"{escape(str(edu.get('degree', '')))} — <font color='#475569'>{escape(str(edu.get('institution', '')))}</font>"
            right_parts = [str(edu.get("year", "")).strip(), str(edu.get("score", "")).strip()]
            right = escape(" | ".join(p for p in right_parts if p))
            story.append(_right_aligned_row(left, right, left_head, right_head, content_width, right_ratio=0.40))

    # Certifications
    if chosen_certs:
        add_section("Certifications")
        for c in chosen_certs:
            if c.strip():
                story.append(Paragraph(f"• {escape(c.strip())}", bullet_style))

    story.append(Spacer(1, 2))
    doc.build(story)
    return out_path
