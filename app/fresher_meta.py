from __future__ import annotations

import re
from typing import Any

# Indian fresher-specific JD signals: batch/passout year, CGPA, branch, backlogs,
# service bond, stipend/CTC, and likely fresher scam warnings.

PASSOUT_RE = re.compile(r"\b(202[3-9])\s*(?:batch|pass[\s-]?outs?|graduates?|graduating)?\b", re.IGNORECASE)
PASSOUT_CONTEXT_RE = re.compile(r"\b(?:batch|pass[\s-]?out|graduat|final\s+year|class\s+of|eligible\s+years?)\b", re.IGNORECASE)

CGPA_RE = re.compile(
    r"(?:\b(?:cgpa|gpa)\s*(?:of\s*|>=|≥|:|above|min(?:imum)?\.?\s*)?\s*([5-9](?:\.\d{1,2})?)\b"
    r"|\bmin(?:imum)?\.?\s*([5-9](?:\.\d{1,2})?)\s*(?:cgpa|gpa)\b)",
    re.IGNORECASE,
)
# Only treat percentages as academic cutoffs when academic context is present (never "99% uptime"!)
ACADEMIC_PCT_RE = re.compile(
    r"\b([5-9]\d)\s*(?:%|percent)\s*(?:and\s+above|or\s+above|throughout|aggregate|minimum|in\s+b\.?tech|in\s+graduation|in\s+10th|in\s+12th|marks)?\b",
    re.IGNORECASE,
)
ACADEMIC_CONTEXT_RE = re.compile(
    r"\b(?:aggregate|throughout|marks|score|cgpa|gpa|percentage|percent|graduation|degree|b\.?tech|academics?|10th|12th|or\s+above|and\s+above)\b",
    re.IGNORECASE,
)

BRANCH_PATTERNS: dict[str, str] = {
    "CSE": r"\b(?:cse|computer\s+science)\b",
    "IT": r"\binformation\s+technology\b|\bcse\s*/\s*it\b|\bit\s*/\s*cse\b",
    "AI & DS": r"\b(?:ai\s*&\s*ds|ai/?ml|artificial\s+intelligence|data\s+science)\b",
    "ECE": r"\b(?:ece|electronics\s+and\s+communication)\b",
    "EEE": r"\b(?:eee|electrical\s+and\s+electronics)\b",
    "MCA/BCA": r"\b(?:mca|bca)\b",
}

BOND_RE = re.compile(
    r"([^.!?\n]{0,40}\b(?:\d+(?:\.\d+)?\s*(?:years?|yrs?|months?)\s+(?:service\s+|employment\s+|training\s+)?bond|(?:service|employment|training|mandatory)\s+(?:bond|agreement)|bond\s*(?:[:\-–]|of|for)\s*\d+(?:\.\d+)?\s*(?:years?|yrs?|months?))\b[^.!?\n]{0,40})",
    re.IGNORECASE,
)

COMP_PATTERNS = [
    re.compile(r"(₹|rs\.?\s*|inr\s*)\s*[\d,]+(?:\.\d+)?\s*(?:-|to|–)?\s*[\d,]*(?:\.\d+)?\s*(?:per\s+month|/month|/mo|p\.?m\.?|lpa|lakhs?)?", re.IGNORECASE),
    re.compile(r"\b\d+(?:\.\d+)?\s*(?:-|to|–)?\s*\d*(?:\.\d+)?\s*lpa\b", re.IGNORECASE),
]

FEE_LINE_RE = re.compile(
    r"\b(?:pay\s+(?:a\s+)?(?:fee|rs\.?|inr|₹)|training\s+charges?|registration\s+fee|application\s+fee|security\s+deposit|refundable\s+deposit|enrollment\s+fee|upfront\s+payment)\b",
    re.IGNORECASE,
)

SCAM_RULES: list[tuple[str, str]] = [
    ("Registration fee", r"\b(?:registration|enrollment|onboarding|application)\s+fees?\b(?!\s+processing\s+module)"),
    ("Security deposit", r"\b(?:security|refundable)\s+deposit\b"),
    ("Pay for training", r"\b(?:pay|paid|charge)\s+(?:for\s+)?(?:the\s+)?(?:training|internship|course|certificate)\b|\btraining\s+cum\s+placement\s+fee\b|\bpay\b.{0,30}\btraining\s+charges?\b|\btraining\s+charges?\b"),
    ("Upfront payment", r"\b(?:upfront\s+payment|pay\s+before\s+joining|fee\s+applicable|pay\s+(?:a\s+)?fee\s+of\b.{0,40}|must\s+pay.{0,35}(?:before\s+joining|to\s+join|rs\.?|inr|₹))\b"),
    ("WhatsApp/Telegram-only", r"\b(?:whatsapp|telegram)\s+(?:only|number\s+only|to\s+apply|me\s+at)\b"),
]

# Sentences describing engineering product modules or fee software should not be flagged as scams
NON_SCAM_CONTEXT_RE = re.compile(r"\b(?:module|service|system|pipeline|api|backend|feature|gateway|webhook|integration)\b", re.IGNORECASE)
NEGATED_SCAM_PREFIX_RE = re.compile(r"\b(?:no|zero|free|without|never|do\s+not|don'?t|not\s+ask|not\s+charge|not\s+require|we\s+do\s+not)\b", re.IGNORECASE)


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

    # CGPA / percentage cutoff (never match "99% uptime"!)
    cgpa_cutoff = ""
    cm = CGPA_RE.search(text)
    if cm:
        val = cm.group(1) or cm.group(2)
        cgpa_cutoff = f"CGPA ≥ {val}"
    else:
        for chunk in re.split(r"[\n\r.!?;]+", text):
            cl = chunk.lower()
            if any(bad in cl for bad in ("uptime", "sla", "availability", "accuracy")):
                continue
            if not ACADEMIC_CONTEXT_RE.search(chunk):
                continue
            pm = ACADEMIC_PCT_RE.search(chunk)
            if pm and int(pm.group(1)) >= 50:
                cgpa_cutoff = f"{pm.group(1)}%+"
                break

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

    # Stipend / CTC (skip lines discussing registration/upfront fees so a scam fee is never shown as pay!)
    compensation = ""
    for chunk in re.split(r"[\n\r.!?;]+", text):
        if FEE_LINE_RE.search(chunk):
            continue
        for pat in COMP_PATTERNS:
            m = pat.search(chunk)
            if m:
                val = re.sub(r"\s+", " ", m.group(0)).strip()
                if len(val) >= 4:
                    compensation = val[:60]
                    break
        if compensation:
            break

    # Likely scam flags (skip negated phrases like "We do not ask for any security deposit" and product modules)
    scam_flags: list[dict[str, str]] = []
    for label, pat in SCAM_RULES:
        for chunk in re.split(r"[\n\r.!?;]+", text):
            m = re.search(pat, chunk, re.IGNORECASE)
            if not m:
                continue
            prefix = chunk[max(0, m.start() - 45) : m.start()].lower()
            if NEGATED_SCAM_PREFIX_RE.search(prefix):
                continue
            if label == "Registration fee" and NON_SCAM_CONTEXT_RE.search(chunk):
                continue
            scam_flags.append({"flag": label, "snippet": m.group(0).strip()})
            break

    return {
        "passout_years": sorted(years),
        "cgpa_cutoff": cgpa_cutoff,
        "branches": branches,
        "backlogs": backlogs,
        "service_bond": service_bond,
        "compensation": compensation,
        "scam_flags": scam_flags,
    }
