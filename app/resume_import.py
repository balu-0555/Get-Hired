from __future__ import annotations

import io
import re
from typing import Any

from pypdf import PdfReader

from app.matcher import extract_skills_from_text

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s\-]?)?(?:\d{5}[\s\-]?\d{5}|\d{3}[\s\-]?\d{3}[\s\-]?\d{4})")
GITHUB_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9_.\-]+", re.IGNORECASE)
LINKEDIN_RE = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[A-Za-z0-9_.\-]+/?", re.IGNORECASE)


def extract_resume_facts_from_pdf(pdf_bytes: bytes) -> dict[str, Any]:
    """Extract verifiable contact fields & catalog skills from an uploaded resume PDF."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    pages_text = [(page.extract_text() or "") for page in reader.pages]
    full_text = "\n".join(pages_text).strip()

    email = (EMAIL_RE.search(full_text) or [None])[0] if EMAIL_RE.search(full_text) else ""
    phone = (PHONE_RE.search(full_text) or [None])[0] if PHONE_RE.search(full_text) else ""
    github = (GITHUB_RE.search(full_text) or [None])[0] if GITHUB_RE.search(full_text) else ""
    linkedin = (LINKEDIN_RE.search(full_text) or [None])[0] if LINKEDIN_RE.search(full_text) else ""

    if github and not github.startswith("http"):
        github = f"https://{github}"
    if linkedin and not linkedin.startswith("http"):
        linkedin = f"https://{linkedin}"

    # Best-effort name guess: first short non-empty line
    first_lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()][:5]
    guessed_name = ""
    for ln in first_lines:
        if 2 <= len(ln.split()) <= 4 and "@" not in ln and not re.search(r"\d", ln):
            guessed_name = ln
            break

    skills = extract_skills_from_text(full_text)
    return {
        "full_name": guessed_name,
        "email": email,
        "phone": phone,
        "github": github,
        "linkedin": linkedin,
        "skills": skills,
        "page_count": len(reader.pages),
        "text_preview": full_text[:1500],
    }
