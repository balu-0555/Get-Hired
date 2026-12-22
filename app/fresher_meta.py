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

BRANCH_PATTERNS_RAW: dict[str, str] = {
    "CSE": r"\b(?:cse|computer\s+science)\b",
    "IT": r"\binformation\s+technology\b|\bcse\s*/\s*it\b|\bit\s*/\s*cse\b",
    "AI & DS": r"\b(?:ai\s*&\s*ds|ai/?ml|artificial\s+intelligence|data\s+science)\b",
    "ECE": r"\b(?:ece|electronics\s+and\s+communication)\b",
    "EEE": r"\b(?:eee|electrical\s+and\s+electronics)\b",
    "MCA/BCA": r"\b(?:mca|bca)\b",
}
BRANCH_PATTERNS: dict[str, re.Pattern[str]] = {
    label: re.compile(pat, re.IGNORECASE) for label, pat in BRANCH_PATTERNS_RAW.items()
}

# Linear, backtracking-free service bond regex (replaces slow .{0,40}...{0,40})
BOND_RE = re.compile(
    r"\b(?:"
    r"\d+(?:\.\d+)?\s*(?:years?|yrs?|months?)\s+(?:service\s+|employment\s+|training\s+)?bond"
    r"|(?:service|employment|training|mandatory)\s+(?:bond|agreement)"
    r"|bond\s*(?:[:\-–]|of|for)\s*\d+(?:\.\d+)?\s*(?:years?|yrs?|months?)"
    r")\b",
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

SCAM_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("Registration fee", re.compile(r"\b(?:registration|enrollment|onboarding|application|processing|verification|laptop|uniform|kit)\s+fees?\b(?!\s+processing\s+module)", re.IGNORECASE)),
    ("Security deposit", re.compile(r"\b(?:security|refundable|laptop)\s+deposit\b", re.IGNORECASE)),
    ("Pay for training", re.compile(r"\b(?:pay|paid|charge)\s+(?:for\s+)?(?:the\s+)?(?:training|internship|course|certificate)\b|\btraining\s+cum\s+placement\s+fee\b|\bpay\b.{0,30}\btraining\s+charges?\b|\btraining\s+charges?\b", re.IGNORECASE)),
    ("Upfront payment", re.compile(r"\b(?:upfront\s+payment|pay\s+before\s+joining|fee\s+applicable|pay\s+(?:a\s+)?fee\s+of\b.{0,40}|must\s+pay.{0,35}(?:before\s+joining|to\s+join|rs\.?|inr|₹))\b", re.IGNORECASE)),
    ("WhatsApp/Telegram-only", re.compile(r"\b(?:whatsapp|telegram)\s+(?:only|number\s+only|to\s+apply|me\s+at)\b|\b(?:contact|dm|message|ping|share\s+resume|apply)\s+(?:us\s+|me\s+)?(?:on|via|at)\s+(?:whatsapp|telegram)\b", re.IGNORECASE)),
    ("Free-mail contact", re.compile(r"\b[a-z0-9._%+\-]+@(?:gmail|yahoo|hotmail|outlook|rediffmail|live|ymail)\.com\b", re.IGNORECASE)),
    ("Missing company site", re.compile(r"\b(?:no\s+official\s+website|website\s+(?:is\s+)?under\s+construction|do(?:es)?\s+not\s+have\s+a\s+website|no\s+company\s+website)\b", re.IGNORECASE)),
]

# Unrealistic pay patterns for fresher/intern/entry-level roles
UNREALISTIC_PAY_RE = re.compile(
    r"\b(?:earn\s+(?:up\s+to\s+)?(?:₹|rs\.?\s*|inr\s*)?[\d,]+\s*(?:lakh|lakhs?|k|000)?\s*(?:per\s+(?:day|week|month)|/day|/week|/month)|part[\s-]?time.{0,25}(?:₹|rs\.?\s*)?\s*[3-9]\d{4,}|daily\s+payout\s+of\s+(?:₹|rs\.?\s*)?\s*[2-9]\d{3,})",
    re.IGNORECASE,
)
FRESHER_ROLE_CUE_RE = re.compile(r"\b(?:fresher|intern|internship|trainee|entry[\s-]level|data\s+entry|work\s+from\s+home)\b", re.IGNORECASE)
HIGH_MONTHLY_RE = re.compile(r"(?:₹|rs\.?\s*|inr\s*)\s*([\d,]+)\s*(?:per\s+month|/month|/mo|p\.?m\.?)\b", re.IGNORECASE)
HIGH_LPA_RE = re.compile(r"\b(\d{2,3}(?:\.\d+)?)\s*lpa\b", re.IGNORECASE)

# Sentences describing engineering product modules or fee software should not be flagged as scams
NON_SCAM_CONTEXT_RE = re.compile(r"\b(?:module|service|system|pipeline|api|backend|feature|gateway|webhook|integration)\b", re.IGNORECASE)
NEGATED_SCAM_PREFIX_RE = re.compile(r"\b(?:no|zero|free|without|never|do\s+not|don'?t|not\s+ask|not\s+charge|not\s+require|we\s+do\s+not)\b", re.IGNORECASE)


_SENT_SPLIT_RE = re.compile(r"[\n\r!?;]+|(?<!\d)\.(?=\s|$)")


def _clean_text(s: str) -> str:
    txt = str(s or "").replace("**", "")
    txt = re.sub(r"^(?:[\*\•\-–—]\s+)+", "", txt.strip())
    return re.sub(r"\s+", " ", txt).strip()


def _find_sentence(text: str, pattern: str | re.Pattern[str]) -> str:
    rx = pattern if isinstance(pattern, re.Pattern) else re.compile(pattern, re.IGNORECASE)
    for chunk in _SENT_SPLIT_RE.split(text or ""):
        c = _clean_text(chunk)
        if c and rx.search(c):
            return c[:160]
    return ""


def _extract_profile_academics(profile: dict[str, Any] | None) -> tuple[int | None, float | None]:
    edu_list = (profile or {}).get("education") or []
    batch_year: int | None = None
    cgpa: float | None = None
    if isinstance(edu_list, list) and edu_list:
        ed = edu_list[0] if isinstance(edu_list[0], dict) else {}
        yr_src = f"{ed.get('dates', '')} {ed.get('year', '')} {ed.get('graduation_year', '')}"
        yrs = [int(y) for y in re.findall(r"\b(20[1-3]\d)\b", yr_src)]
        if yrs:
            batch_year = max(yrs)
        score_src = str(ed.get("cgpa") or ed.get("score") or "")
        cm = re.search(r"([4-9](?:\.\d{1,2})?|10(?:\.0+)?)\s*(?:/\s*10)?", score_src)
        if cm:
            val = float(cm.group(1))
            if val <= 10.0:
                cgpa = val
    return batch_year, cgpa


def build_fresher_checklist(
    title: str,
    description: str,
    salary: str = "",
    profile: dict[str, Any] | None = None,
    fm: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """Build per-job fresher checklist (batch year, CGPA cutoff, bond, stipend)
    compared against the user's profile, with exact JD sentences as evidence.
    """
    meta = fm if fm is not None else extract_fresher_meta(title, description)
    text = f"{title or ''}\n{description or ''}"
    user_batch, user_cgpa = _extract_profile_academics(profile)
    rows: list[dict[str, str]] = []

    # 1. Batch / passout year
    batch_years = [int(y) for y in meta.get("passout_years") or [] if str(y).isdigit()]
    batch_sent = ""
    for chunk in _SENT_SPLIT_RE.split(text):
        if PASSOUT_CONTEXT_RE.search(chunk) and PASSOUT_RE.search(chunk):
            batch_sent = _clean_text(chunk)[:160]
            break
    if batch_years:
        jd_label = "/".join(str(y) for y in sorted(batch_years))
        if user_batch is not None:
            ok = user_batch in batch_years
            rows.append({
                "key": "batch_year",
                "label": "Batch year",
                "status": "pass" if ok else "fail",
                "jd_value": jd_label,
                "profile_value": str(user_batch),
                "comparison": "Matches your batch" if ok else f"Your batch ({user_batch}) not listed",
                "evidence": batch_sent,
            })
        else:
            rows.append({
                "key": "batch_year",
                "label": "Batch year",
                "status": "neutral",
                "jd_value": jd_label,
                "profile_value": "Not set",
                "comparison": "Add graduation year in Profile",
                "evidence": batch_sent,
            })
    else:
        rows.append({
            "key": "batch_year",
            "label": "Batch year",
            "status": "neutral",
            "jd_value": "Not specified",
            "profile_value": str(user_batch) if user_batch is not None else "Not set",
            "comparison": "No batch restriction found",
            "evidence": "",
        })

    # 2. CGPA / percentage cutoff
    cgpa_cutoff = str(meta.get("cgpa_cutoff") or "")
    cgpa_sent = ""
    if cgpa_cutoff:
        cgpa_sent = _find_sentence(text, CGPA_RE)
        if not cgpa_sent:
            for chunk in re.split(r"[\n\r.!?;]+", text):
                cl = chunk.lower()
                if any(b in cl for b in ("uptime", "sla", "availability", "accuracy")):
                    continue
                if ACADEMIC_CONTEXT_RE.search(chunk) and ACADEMIC_PCT_RE.search(chunk):
                    cgpa_sent = re.sub(r"\s+", " ", chunk).strip()[:160]
                    break
        req_num_m = re.search(r"(\d+(?:\.\d+)?)", cgpa_cutoff)
        req_num = float(req_num_m.group(1)) if req_num_m else None
        is_pct = "%" in cgpa_cutoff
        if user_cgpa is not None and req_num is not None:
            effective = user_cgpa * 10.0 if is_pct else user_cgpa
            ok = effective >= req_num
            rows.append({
                "key": "cgpa_cutoff",
                "label": "CGPA cutoff",
                "status": "pass" if ok else "fail",
                "jd_value": cgpa_cutoff,
                "profile_value": f"{user_cgpa:g}/10",
                "comparison": "Meets cutoff" if ok else "Below cutoff",
                "evidence": cgpa_sent,
            })
        else:
            rows.append({
                "key": "cgpa_cutoff",
                "label": "CGPA cutoff",
                "status": "neutral",
                "jd_value": cgpa_cutoff,
                "profile_value": f"{user_cgpa:g}/10" if user_cgpa is not None else "Not set",
                "comparison": "Add CGPA in Profile to verify",
                "evidence": cgpa_sent,
            })
    else:
        rows.append({
            "key": "cgpa_cutoff",
            "label": "CGPA cutoff",
            "status": "neutral",
            "jd_value": "Not specified",
            "profile_value": f"{user_cgpa:g}/10" if user_cgpa is not None else "Not set",
            "comparison": "No marks cutoff found",
            "evidence": "",
        })

    # 3. Service bond
    bond = str(meta.get("service_bond") or "")
    if bond:
        bond_sent = _find_sentence(text, BOND_RE) or bond
        rows.append({
            "key": "bond",
            "label": "Bond",
            "status": "warn",
            "jd_value": bond,
            "profile_value": "Check terms",
            "comparison": "Bond/agreement mentioned — review duration",
            "evidence": bond_sent,
        })
    else:
        no_bond_sent = _find_sentence(text, r"\bno\s+(?:service\s+)?(?:bond|agreement)\b")
        rows.append({
            "key": "bond",
            "label": "Bond",
            "status": "pass" if no_bond_sent else "neutral",
            "jd_value": "No bond" if no_bond_sent else "None mentioned",
            "profile_value": "—",
            "comparison": "Explicitly states no bond" if no_bond_sent else "No bond clause found",
            "evidence": no_bond_sent,
        })

    # 4. Stipend / CTC
    comp = str(meta.get("compensation") or "")
    sal_clean = str(salary or "").strip()
    comp_sent = ""
    for chunk in _SENT_SPLIT_RE.split(text):
        if FEE_LINE_RE.search(chunk):
            continue
        if any(p.search(chunk) for p in COMP_PATTERNS):
            comp_sent = _clean_text(chunk)[:160]
            break
    if comp or sal_clean:
        rows.append({
            "key": "stipend",
            "label": "Stipend / CTC",
            "status": "pass",
            "jd_value": sal_clean or comp,
            "profile_value": "Listed",
            "comparison": "Pay disclosed in listing",
            "evidence": comp_sent or sal_clean,
        })
    else:
        rows.append({
            "key": "stipend",
            "label": "Stipend / CTC",
            "status": "neutral",
            "jd_value": "Not disclosed",
            "profile_value": "—",
            "comparison": "Ask recruiter about compensation",
            "evidence": "",
        })

    return rows


_NO_ACTIVE_BACKLOGS_RE = re.compile(r"\bno\s+active\s+backlogs?\b", re.IGNORECASE)
_NO_BACKLOGS_RE = re.compile(r"\bno\s+(?:standing\s+|history\s+of\s+)?backlogs?\b|\bzero\s+backlogs?\b", re.IGNORECASE)
_NO_BOND_RE = re.compile(r"\bno\s+(?:service\s+)?(?:bond|agreement)\b", re.IGNORECASE)


def extract_fresher_meta(title: str, description: str) -> dict[str, Any]:
    text = f"{title or ''}\n{description or ''}"
    low = text.lower()
    chunks = _SENT_SPLIT_RE.split(text)

    # Passout / batch years (only keep years appearing near batch/graduation context)
    years: list[str] = []
    for chunk in chunks:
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
        for chunk in chunks:
            cl = chunk.lower()
            if any(bad in cl for bad in ("uptime", "sla", "availability", "accuracy")):
                continue
            if not ACADEMIC_CONTEXT_RE.search(chunk):
                continue
            pm = ACADEMIC_PCT_RE.search(chunk)
            if pm and int(pm.group(1)) >= 50:
                cgpa_cutoff = f"{pm.group(1)}%+"
                break

    # Branches (precompiled)
    branches = [label for label, rx in BRANCH_PATTERNS.items() if rx.search(low)]

    # Backlogs (precompiled)
    backlogs = ""
    if _NO_ACTIVE_BACKLOGS_RE.search(low):
        backlogs = "No active backlogs"
    elif _NO_BACKLOGS_RE.search(low):
        backlogs = "No backlogs"

    # Service bond / agreement (linear regex, return surrounding clean sentence snippet)
    service_bond = ""
    bm = BOND_RE.search(text)
    if bm:
        start = max(0, bm.start() - 35)
        end = min(len(text), bm.end() + 35)
        snippet = _clean_text(text[start:end].split("\n")[0] if "\n" in text[start:bm.start()] else text[start:end])
        if not _NO_BOND_RE.search(snippet):
            service_bond = _clean_text(bm.group(0))[:100]

    # Stipend / CTC (skip lines discussing registration/upfront fees so a scam fee is never shown as pay!)
    compensation = ""
    for chunk in chunks:
        if FEE_LINE_RE.search(chunk):
            continue
        for pat in COMP_PATTERNS:
            m = pat.search(chunk)
            if m:
                val = _clean_text(m.group(0))
                if len(val) >= 4:
                    compensation = val[:60]
                    break
        if compensation:
            break

    # Likely scam flags (precompiled, skip negated phrases & product modules)
    scam_flags: list[dict[str, str]] = []
    seen_flags: set[str] = set()
    for label, rx in SCAM_RULES:
        for chunk in chunks:
            m = rx.search(chunk)
            if not m:
                continue
            prefix = chunk[max(0, m.start() - 45) : m.start()].lower()
            if label != "Missing company site" and NEGATED_SCAM_PREFIX_RE.search(prefix):
                continue
            if label == "Registration fee" and NON_SCAM_CONTEXT_RE.search(chunk):
                continue
            sent = _clean_text(chunk)[:160]
            if label not in seen_flags:
                seen_flags.add(label)
                scam_flags.append({"flag": label, "snippet": m.group(0).strip(), "sentence": sent})
            break

    # Unrealistic pay check (with matching sentence)
    if FRESHER_ROLE_CUE_RE.search(text):
        for chunk in chunks:
            if FEE_LINE_RE.search(chunk):
                continue
            c_clean = _clean_text(chunk)
            if not c_clean:
                continue
            um = UNREALISTIC_PAY_RE.search(c_clean)
            if um and "Unrealistic pay" not in seen_flags:
                seen_flags.add("Unrealistic pay")
                scam_flags.append({"flag": "Unrealistic pay", "snippet": um.group(0).strip(), "sentence": c_clean[:160]})
                break
            mm = HIGH_MONTHLY_RE.search(c_clean)
            if mm:
                try:
                    amt = int(mm.group(1).replace(",", ""))
                    if amt >= 100000 and "Unrealistic pay" not in seen_flags:
                        seen_flags.add("Unrealistic pay")
                        scam_flags.append({"flag": "Unrealistic pay", "snippet": mm.group(0).strip(), "sentence": c_clean[:160]})
                        break
                except ValueError:
                    pass
            lm = HIGH_LPA_RE.search(c_clean)
            if lm:
                try:
                    lpa = float(lm.group(1))
                    if lpa >= 30.0 and "Unrealistic pay" not in seen_flags:
                        seen_flags.add("Unrealistic pay")
                        scam_flags.append({"flag": "Unrealistic pay", "snippet": lm.group(0).strip(), "sentence": c_clean[:160]})
                        break
                except ValueError:
                    pass

    return {
        "passout_years": sorted(years),
        "cgpa_cutoff": cgpa_cutoff,
        "branches": branches,
        "backlogs": backlogs,
        "service_bond": service_bond,
        "compensation": compensation,
        "scam_flags": scam_flags,
    }
