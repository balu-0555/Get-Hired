from __future__ import annotations

import re
from typing import Any

# Indian fresher-specific JD signals: batch/passout year, CGPA, branch, backlogs,
# service bond, stipend/CTC, and likely fresher scam warnings.

PASSOUT_RE = re.compile(r"\b(202[3-9])\s*(?:batch|pass[\s-]?outs?|graduates?|graduating)?\b", re.IGNORECASE)
PASSOUT_CONTEXT_RE = re.compile(r"\b(?:batch|pass[\s-]?out|graduat|final\s+year|class\s+of|eligible\s+years?)\b", re.IGNORECASE)

CGPA_RE = re.compile(r"\b(?:cgpa|gpa)\s*(?:of\s*|>=|≥|:|above|min(?:imum)?\.?\s*)?\s*([5-9](?:\.\d{1,2})?)\b", re.IGNORECASE)
PCT_RE = re.compile(r"\b([5-9]\d)\s*%\s*(?:and\s+above|or\s+above|throughout|aggregate|minimum|in\s+b\.?tech|in\s+graduation)?\b", re.IGNORECASE)

BRANCH_PATTERNS: dict[str, str] = {
    "CSE": r"\b(?:cse|computer\s+science)\b",
    "IT": r"\binformation\s+technology\b|\bcse\s*/\s*it\b|\bit\s*/\s*cse\b",
    "AI & DS": r"\b(?:ai\s*&\s*ds|ai/?ml|artificial\s+intelligence|data\s+science)\b",
    "ECE": r"\b(?:ece|electronics\s+and\s+communication)\b",
    "EEE": r"\b(?:eee|electrical\s+and\s+electronics)\b",
    "MCA/BCA": r"\b(?:mca|bca)\b",
}

BOND_RE = re.compile(
    r"([^.!?\n]{0,40}\b(?:\d+(?:\.\d+)?\s*(?:years?|yrs?|months?)\s+)?(?:service\s+(?:bond|agreement)|employment\s+bond|training\s+bond|bond\s+of\s+\d+\s*(?:years?|yrs?|months?)|mandatory\s+bond)\b[^.!?\n]{0,40})",
    re.IGNORECASE,
)

COMP_PATTERNS = [
    re.compile(r"(₹|rs\.?\s*|inr\s*)\s*[\d,]+(?:\.\d+)?\s*(?:-|to|–)?\s*[\d,]*(?:\.\d+)?\s*(?:per\s+month|/month|/mo|p\.?m\.?|lpa|lakhs?)?", re.IGNORECASE),
    re.compile(r"\b\d+(?:\.\d+)?\s*(?:-|to|–)?\s*\d*(?:\.\d+)?\s*lpa\b", re.IGNORECASE),
]

SCAM_RULES: list[tuple[str, str]] = [
    ("Registration fee", r"\b(?:registration|enrollment|onboarding|processing|application)\s+fees?\b"),
    ("Security deposit", r"\b(?:security|refundable)\s+deposit\b"),
    ("Pay for training", r"\b(?:pay|paid|charge)\s+(?:for\s+)?(?:the\s+)?(?:training|internship|course|certificate)\b|\btraining\s+cum\s+placement\s+fee\b"),
    ("Upfront payment", r"\b(?:upfront\s+payment|pay\s+before\s+joining|fee\s+applicable)\b"),
    ("WhatsApp/Telegram-only", r"\b(?:whatsapp|telegram)\s+(?:only|number\s+only|to\s+apply|me\s+at)\b"),
]


def extract_fresher_meta(title: str, description: str) -> dict[str, Any]:
    text = f"{title or ''}\n{description or ''}"
    low = text.lower()

    # Passout / batch years (only keep years appearing near batch/graduation context)
    years: list[str] = []
    for chunk in re.split(r"[\n\r.!?;]+", text):
        if PASSOUT_CONTEXT_RE.search(chunk):
            for y in PASSOUT_RE.findall(chunk):
                if y not in years:
                    years.append(y)

    # CGPA / percentage cutoff
    cgpa_cutoff = ""
    cm = CGPA_RE.search(text)
    if cm:
        cgpa_cutoff = f"CGPA ≥ {cm.group(1)}"
    else:
        pm = PCT_RE.search(text)
        if pm and int(pm.group(1)) >= 50:
            cgpa_cutoff = f"{pm.group(1)}%+"

    # Branches
    branches = [label for label, pat in BRANCH_PATTERNS.items() if re.search(pat, low)]

    # Backlogs
    backlogs = ""
    if re.search(r"\bno\s+active\s+backlogs?\b", low):
        backlogs = "No active backlogs"
    elif re.search(r"\bno\s+(?:standing\s+|history\s+of\s+)?backlogs?\b|\bzero\s+backlogs?\b", low):
        backlogs = "No backlogs"

    # Service bond / agreement
    service_bond = ""
    bm = BOND_RE.search(text)
    if bm:
        snippet = re.sub(r"\s+", " ", bm.group(1)).strip()
        if not re.search(r"\bno\s+(?:service\s+)?(?:bond|agreement)\b", snippet, re.IGNORECASE):
            service_bond = snippet[:100]

    # Stipend / CTC
    compensation = ""
    for pat in COMP_PATTERNS:
        m = pat.search(text)
        if m:
            val = re.sub(r"\s+", " ", m.group(0)).strip()
            if len(val) >= 4:
                compensation = val[:60]
                break

    # Likely scam flags
    scam_flags: list[dict[str, str]] = []
    for label, pat in SCAM_RULES:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            # Skip negated fee mentions like "no registration fee"
            start = max(0, m.start() - 16)
            prefix = text[start : m.start()].lower()
            if re.search(r"\b(?:no|zero|free|without|never)\b", prefix):
                continue
            scam_flags.append({"flag": label, "snippet": m.group(0).strip()})

    return {
        "passout_years": sorted(years),
        "cgpa_cutoff": cgpa_cutoff,
        "branches": branches,
        "backlogs": backlogs,
        "service_bond": service_bond,
        "compensation": compensation,
        "scam_flags": scam_flags,
    }
