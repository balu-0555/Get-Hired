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
    # Unescape first so HTML-encoded tags (e.g. &lt;p&gt;) are properly stripped too.
    cleaned = unescape(text)
    cleaned = TAG_RE.sub(" ", cleaned)
    cleaned = unescape(cleaned)
    cleaned = TAG_RE.sub(" ", cleaned)
    return WS_RE.sub(" ", cleaned).strip()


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
