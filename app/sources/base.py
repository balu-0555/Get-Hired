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
    # Drop <script> and <style> elements along with their contents completely.
    cleaned = re.sub(r"<\s*(script|style)\b[^>]*>.*?<\s*/\s*\1\s*>", " ", cleaned, flags=re.IGNORECASE | re.DOTALL)
    # Convert HTML structure to plain-text line breaks & bullets BEFORE stripping tags.
    cleaned = re.sub(r"<\s*br\s*/?\s*>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<\s*li\b[^>]*>", "\n• ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<\s*/\s*(?:p|div|li|h[1-6]|tr|ul|ol|section|article)\s*>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<\s*h[1-6]\b[^>]*>", "\n\n", cleaned, flags=re.IGNORECASE)
    cleaned = TAG_RE.sub("", cleaned)
    # Collapse horizontal whitespace inside each line while keeping meaningful newlines
    # and removing blank lines between consecutive bullet items.
    raw_lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in cleaned.split("\n")]
    out_lines: list[str] = []
    for i, ln in enumerate(raw_lines):
        if not ln:
            prev_is_bullet = bool(out_lines and out_lines[-1].startswith("• "))
            next_non_empty = next((x for x in raw_lines[i + 1 :] if x), "")
            next_is_bullet = next_non_empty.startswith("• ")
            if prev_is_bullet and next_is_bullet:
                continue
            if out_lines and out_lines[-1] != "":
                out_lines.append("")
        else:
            out_lines.append(ln)
    while out_lines and out_lines[-1] == "":
        out_lines.pop()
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
