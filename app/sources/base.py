from __future__ import annotations

import hashlib
import re
from html import unescape
from typing import Any

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
STOP_QUERY_WORDS = {"fresher", "freshers", "entry", "level", "junior", "intern", "internship", "job", "jobs", "role", "roles"}


def query_matches_text(query: str, text: str) -> bool:
    """Match query words separately; treat 'fresher' as an eligibility level filter, not required literal text."""
    raw = (query or "").strip().lower()
    if not raw:
        return True
    tokens = [t for t in re.findall(r"[a-z0-9+#.]{2,}", raw) if t not in STOP_QUERY_WORDS]
    if not tokens:
        return True
    hay = (text or "").lower()
    return all(tok in hay for tok in tokens)


def strip_html(text: str) -> str:
    if not text:
        return ""
    # Unescape first so HTML-encoded tags (e.g. &lt;p&gt;) are handled properly.
    cleaned = unescape(text)
    cleaned = unescape(cleaned)
    # Convert HTML structure to plain-text line breaks & bullets BEFORE stripping tags.
    cleaned = re.sub(r"<\s*br\s*/?\s*>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<\s*li\b[^>]*>", "\n• ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<\s*/\s*(?:p|div|li|h[1-6]|tr|ul|ol|section|article)\s*>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<\s*h[1-6]\b[^>]*>", "\n\n", cleaned, flags=re.IGNORECASE)
    cleaned = TAG_RE.sub("", cleaned)
    # Collapse horizontal whitespace inside each line while keeping meaningful newlines.
    lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in cleaned.split("\n")]
    out_lines: list[str] = []
    prev_blank = False
    for ln in lines:
        if not ln:
            if not prev_blank and out_lines:
                out_lines.append("")
            prev_blank = True
        else:
            out_lines.append(ln)
            prev_blank = False
    return "\n".join(out_lines).strip()


def make_external_id(source: str, unique_key: str) -> str:
    digest = hashlib.sha1(f"{source}:{unique_key}".encode("utf-8")).hexdigest()[:16]
    return f"{source}_{digest}"


def normalize_posting(
    *,
    source: str,
    unique_key: str,
    title: str,
    company: str,
    location: str = "",
    url: str = "",
    description: str = "",
    remote_flag: bool = False,
    visa_flag: bool = False,
    salary: str = "",
    posted_at: str = "",
) -> dict[str, Any]:
    return {
        "external_id": make_external_id(source, unique_key),
        "source": source,
        "title": strip_html(title)[:200],
        "company": strip_html(company)[:160],
        "location": strip_html(location)[:160],
        "url": (url or "").strip(),
        "description": strip_html(description)[:12000],
        "remote_flag": bool(remote_flag),
        "visa_flag": bool(visa_flag),
        "salary": strip_html(salary)[:120],
        "posted_at": str(posted_at or "")[:40],
    }
