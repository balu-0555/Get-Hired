from __future__ import annotations

import re
from typing import Any

# Eligibility tags exposed in the UI & filters
TAG_INDIA_LOCATION = "india_location"
TAG_INDIA_REMOTE = "india_remote"
TAG_WORLDWIDE_REMOTE = "worldwide_remote"
TAG_VISA_SPONSORSHIP = "visa_sponsorship"
TAG_REGION_LOCKED = "region_locked"
TAG_LANGUAGE_MISMATCH = "language_mismatch"
TAG_CLEARANCE_LOCKED = "clearance_locked"
TAG_OFF_TARGET = "off_target_role"
TAG_INSTITUTE_LOCKED = "institute_restricted"
TAG_DEGREE_LOCKED = "degree_restricted"
TAG_UNCLEAR = "unclear"

ELIGIBILITY_LABELS = {
    TAG_INDIA_LOCATION: "India (Location)",
    TAG_INDIA_REMOTE: "India (Remote)",
    TAG_WORLDWIDE_REMOTE: "Worldwide Remote",
    TAG_VISA_SPONSORSHIP: "Visa Sponsorship",
    TAG_REGION_LOCKED: "Region-Locked",
    TAG_LANGUAGE_MISMATCH: "Language Mismatch",
    TAG_CLEARANCE_LOCKED: "Security Clearance / Citizenship",
    TAG_OFF_TARGET: "Off-Target Role",
    TAG_INSTITUTE_LOCKED: "Institute Restricted",
    TAG_DEGREE_LOCKED: "Degree Restricted (Master's)",
    TAG_UNCLEAR: "Location Unclear",
}

OFF_TARGET_TITLE_PATTERNS = [
    r"\baccount\s+executive\b",
    r"\bsales\b",
    r"\bbusiness\s+development\b",
    r"\bcopywriter\b",
    r"\bfreelance\s+writer\b",
    r"\bcontent\s+writer\b",
    r"\bbookkeeper\b",
    r"\baccountant\b",
    r"\boffice\s+assistant\b",
    r"\brecruiter\b",
    r"\btalent\s+acquisition\b",
    r"\bhuman\s+resources\b",
    r"\bcommunity\s*&\s*belonging\b",
    r"\bmarketing\b",
    r"\bdigital\s+marketing\b",
    r"\bbrand\s+manager\b",
    r"\bgraphic\s+designer\b",
    r"\bvideo\s+editor\b",
    r"\bparalegal\b",
    r"\blegal\s+counsel\b",
    r"\bnurse\b",
    r"\btherapist\b",
    r"\bphysician\b",
    r"\bpharmacist\b",
    r"\bcustodian\b",
    r"\bdriver\b",
    r"\bmechanical\s+engineer\b",
    r"\bcivil\s+engineer\b",
    r"\belectrical\s+engineer\b",
    r"\btechnical\s+trainer\b",
    r"\bsite\s+supervisor\b",
    r"\bsite\s+engineer\b",
    r"\bpatent\s+analyst\b",
    r"\bhardware\s+(?:developer|engineer|design)\b",
    r"\belectronics\s+(?:design|engineer|developer|hardware)\b",
]

MASTERS_REQUIRED_PATTERNS = [
    r"\bacademic\s+qualification\s*:\s*master'?s\b",
    r"\bmaster'?s\s+degree\s+(?:is\s+)?required\b",
    r"\bmust\s+hold\s+a\s+master'?s\b",
    r"\b(?:m\.?tech|m\.?s\.?|m\.?sc|phd)\s+(?:degree\s+)?(?:is\s+)?(?:required|mandatory)\b",
    r"\bqualification\s*:\s*(?:master'?s|m\.?tech|m\.?s\.?|m\.?sc|phd)\b",
]
_OFF_TARGET_TITLE_RX = [re.compile(p, re.IGNORECASE) for p in OFF_TARGET_TITLE_PATTERNS]
_MASTERS_REQUIRED_RX = [re.compile(p, re.IGNORECASE) for p in MASTERS_REQUIRED_PATTERNS]

MIXED_FRESHER_EXP_RE = re.compile(
    r"\b(\d{1,2})\+?\s*(?:years?|yrs?)\s+of\s+experience\s*\(\s*freshers?\s+(?:can|may)\s+(?:also\s+)?apply\s*\)",
    re.IGNORECASE,
)

EXTENSIVE_EXP_RE = re.compile(
    r"\bextensive\s+(?:hands[\s-]on\s+)?experience\b",
    re.IGNORECASE,
)

INSTITUTE_ONLY_RE = re.compile(
    r"(?:\binstitute\s*:\s*([^.!?\n]{3,60}?)\s+only\b|\b((?:iit|nit|iiit|bits)(?:\s+[a-z]+)?)\s+only\b|\bonly\s+(?:for\s+)?((?:iit|nit|iiit|bits)(?:\s+[a-z]+)?)\s+(?:graduates?|students?|alumni|candidates?)\b)",
    re.IGNORECASE,
)

CLEARANCE_DEALBREAKER_PATTERNS = [
    r"\bsecurity\s+clearance\b",
    r"\bsicherheitsüberprüfung\b",
    r"\bts/?sci\b",
    r"\bsecret\s+clearance\b",
    r"\btop\s+secret\b",
    r"\bpoly(?:graph)?\s+(?:level\s+)?clearance\b",
    r"\blevel\s+clearance\b",
    r"\bitar\b",
    r"\bdefense\s+clearance\b",
    r"\bgovernment\s+clearance\b",
    r"\bcitizenship\s+(?:is\s+)?required\b",
    r"\bmust\s+be\s+a\s+(?:us|u\.s\.|german|eu|uk|canadian|australian)\s+citizen\b",
    r"\bactive\s+(?:dod|secret|ts|full\s+scope\s+poly)\s+(?:level\s+)?clearance\b",
]
_CLEARANCE_RX = [re.compile(p, re.IGNORECASE) for p in CLEARANCE_DEALBREAKER_PATTERNS]

# Stopword/cue detection for non-English postings (common on global/EU boards like Arbeitnow)
NON_ENGLISH_CUES: dict[str, list[str]] = {
    "German": [
        r"\b(?:wir\s+suchen|deine\s+aufgaben|was\s+du\s+mitbringst|du\s+bist|über\s+uns|unser\s+team|m/w/d|w/m/d|d/m/w|stellenanzeige|mitarbeiter|entwicklung|erfahrung\s+mit|kenntnisse\s+in|vollzeit|teilzeit|unbefristet|werkstudent|praktikum|ausbildung|bewerben|deutschkenntnisse|englischkenntnisse)\b",
        r"\b(?:und|der|die|das|ist|mit|für|auf|nicht|auch|ein|eine|einer|eines|bei|nach|oder|zur|zum)\b",
    ],
    "French": [
        r"\b(?:nous\s+recherchons|vos\s+missions|profil\s+recherché|h/f|f/h|cdi|cdd|offre\s+de\s+stage|stage\s+de|un\s+stage|en\s+stage|alternance|développeur|ingénieur|expérience\s+en|connaissance\s+de|poste\s+basé|rejoignez|équipe|entreprise|compétences|français|maîtrise\s+de)\b",
        r"\b(?:les|des|une|dans|pour|avec|sur|par|plus|pas|être|avoir|nous|vous|est|sont|qui|que)\b",
    ],
    "Spanish": [
        r"\b(?:buscamos|tus\s+funciones|requisitos|ofrecemos|desarrollador|ingeniero|experiencia\s+en|conocimientos\s+en|incorporación|remoto\s+desde|equipo|empresa|habilidades|imprescindible)\b",
        r"\b(?:los|las|una|unos|para|con|por|como|más|pero|del|que|está|son)\b",
    ],
    "Dutch": [
        r"\b(?:wij\s+zoeken|wat\s+ga\s+je\s+doen|wat\s+breng\s+je\s+mee|ontwikkelaar|ervaring\s+met|kennis\s+van|vacature|ons\s+team|werken\s+bij|solliciteer|nederlands|voltijd|deeltijd)\b",
    ],
}

# Languages we check for explicit requirement statements (both foreign & South Indian regional languages)
CHECKED_LANGUAGES = [
    "french", "german", "spanish", "dutch", "italian", "portuguese", "japanese",
    "korean", "mandarin", "chinese", "arabic", "russian", "polish", "swedish",
    "norwegian", "danish", "finnish", "turkish", "burmese", "myanmar", "vietnamese",
    "thai", "indonesian", "malay", "tagalog", "hebrew", "fula", "fulani", "swahili",
    "tamil", "kannada", "malayalam", "marathi", "bengali", "gujarati", "punjabi", "odia", "urdu",
]


_REQ_VERBS = r"(?:fluent(?:\s+in)?|proficient(?:\s+in)?|native(?:\s+speaker(?:\s+of)?)?|mandatory|required|must\s+speak|knowledge\s+of|c[12]|b2|spoken\s+and\s+written|strong\s+command\s+of|proficiency\s+in)"
_NON_ENGLISH_RX: dict[str, list[re.Pattern[str]]] = {
    lang: [re.compile(p) for p in pats] for lang, pats in NON_ENGLISH_CUES.items()
}
_LANG_TITLE_RX: dict[str, re.Pattern[str]] = {
    lang: re.compile(rf"\b{lang}\s+(?:language|speaker|translator|interpreter|annotator|contributor|writer|reviewer|specialist)\b")
    for lang in CHECKED_LANGUAGES
}
_LANG_P1_RX: dict[str, re.Pattern[str]] = {
    lang: re.compile(rf"\b{_REQ_VERBS}\s+(?:\w+\s+){{0,2}}{lang}\b")
    for lang in CHECKED_LANGUAGES
}
_LANG_P2_RX: dict[str, re.Pattern[str]] = {
    lang: re.compile(rf"\b{lang}\s+(?:is\s+)?(?:required|mandatory|essential|must|fluent|proficiency|speaker|language\s+required)\b")
    for lang in CHECKED_LANGUAGES
}
_GERMAN_MARKER_RX = re.compile(r"\((?:m/w/d|w/m/d|d/m/w|m/f/d)\)")
_FRENCH_MARKER_RX = re.compile(r"\((?:h/f|f/h)\)")
_BILINGUAL_TITLE_RX = re.compile(r"\bbilingual\b.*\(([^)]+)\)")


def detect_language_issue(
    title: str,
    description: str,
    spoken_languages: list[str] | None = None,
) -> str | None:
    """Return a short reason string if posting is written in or requires an unsupported language."""
    known = {str(l).strip().lower() for l in (spoken_languages or ["English", "Telugu", "Hindi"])}
    text = f"{title}\n{description}"
    low = text.lower()
    title_low = (title or "").lower()

    # 1. Title gender markers common in German/French job boards
    if "german" not in known and _GERMAN_MARKER_RX.search(title_low):
        return "German job posting (m/w/d)"
    if "french" not in known and _FRENCH_MARKER_RX.search(title_low):
        return "French job posting (H/F)"

    # 1b. Bilingual titles like "Bilingual Project Contributor (Hebrew / English)"
    bilingual_m = _BILINGUAL_TITLE_RX.search(title_low)
    if bilingual_m:
        langs_in_title = [p.strip().split()[0] for p in re.split(r"[/,&+]", bilingual_m.group(1))]
        for lang in langs_in_title:
            if lang and lang not in known and lang != "english":
                return f"Requires {lang.title()} language (bilingual role)"

    # 1c. Language-specific contributor/translator/speaker titles (e.g., "Burmese Language Project Contributor")
    for lang in CHECKED_LANGUAGES:
        if lang in known:
            continue
        if _LANG_TITLE_RX[lang].search(title_low):
            return f"Requires {lang.title()} language"

    # 2. Check if the posting text itself is written in a non-English language
    for lang, rxs in _NON_ENGLISH_RX.items():
        if lang.lower() in known:
            continue
        strong_hits = len(rxs[0].findall(low))
        if strong_hits >= 2:
            return f"Written in {lang}"
        if len(rxs) > 1 and strong_hits >= 1:
            stop_hits = len(rxs[1].findall(low))
            if stop_hits >= 12:
                return f"Written in {lang}"
        if len(rxs) > 1 and len(rxs[1].findall(low)) >= 25:
            return f"Written in {lang}"

    # 3. Check explicit language requirement phrases (foreign + regional languages)
    for lang in CHECKED_LANGUAGES:
        if lang in known:
            continue
        if _LANG_P1_RX[lang].search(low) or _LANG_P2_RX[lang].search(low):
            return f"Requires {lang.title()} language"

    return None

INDIA_CITIES = {
    "bengaluru", "bangalore", "hyderabad", "pune", "chennai", "mumbai",
    "navi mumbai", "thane", "noida", "gurugram", "gurgaon", "delhi",
    "new delhi", "ncr", "kolkata", "ahmedabad", "kochi", "coimbatore",
    "jaipur", "indore", "chandigarh", "thiruvananthapuram", "trivandrum",
    "nagpur", "mysuru", "mysore", "visakhapatnam", "vizag", "surat",
}

WORLDWIDE_PATTERNS = [
    r"\bworldwide\b",
    r"\banywhere\b",
    r"\bglobal\s+remote\b",
    r"\bwork\s+from\s+anywhere\b",
    r"\bremote\s*[-–—/(]?\s*(?:global|worldwide|any\s+location|international)",
    r"\bany\s+country\b",
    r"\bno\s+location\s+restriction",
    r"\blocation\s+independent\b",
]

REGION_LOCK_PATTERNS = [
    r"\bus\s+only\b",
    r"\bu\.s\.?\s+only\b",
    r"\bunited\s+states\s+only\b",
    r"\bmust\s+(?:be\s+)?(?:located|reside|based|live)\s+in\s+(?:the\s+)?(?:us|u\.s\.|usa|united\s+states|canada|uk|eu|europe|germany|australia)",
    r"\bauthorized\s+to\s+work\s+in\s+the\s+(?:us|u\.s\.|usa|united\s+states|uk|canada|eu|australia)",
    r"\bus\s+(?:citizen|citizenship|resident|work\s+authorization)\b",
    r"\b(?:remote|based)\s*[-–—,(]?\s*(?:us|usa|u\.s\.|uk|canada|eu|europe|emea|latam|americas|australia)\s+only\b",
    r"\bonly\s+(?:us|usa|uk|canada|eu|europe)\b",
    r"\bno\s+visa\s+sponsorship\b",
    r"\bunable\s+to\s+sponsor\b",
    r"\bcannot\s+sponsor\b",
]

NEGATED_VISA_PATTERNS = [
    r"\bno\s+(?:visa\s+sponsorship|relocation(?:\s+assistance|\s+support|\s+package)?)\b",
    r"\bwithout\s+(?:visa\s+sponsorship|relocation(?:\s+assistance|\s+support)?)\b",
    r"\bnot\s+(?:able\s+to\s+|offering\s+|providing\s+)?(?:sponsor(?:ing)?|visa\s+sponsorship|relocation(?:\s+assistance|\s+support)?)\b",
    r"\b(?:do|does|will|can)\s*not\s+(?:offer|provide|sponsor)\b.{0,30}\b(?:visa|sponsorship|relocation)\b",
    r"\bwon'?t\s+(?:offer|provide|sponsor)\b.{0,30}\b(?:visa|sponsorship|relocation)\b",
    r"\bunable\s+to\s+(?:offer|provide|sponsor)\b.{0,25}\b(?:visa|sponsorship|relocation)\b",
    r"\bcannot\s+(?:offer|provide|sponsor)\b.{0,25}\b(?:visa|sponsorship|relocation)\b",
    r"\bsponsorship\s+(?:is\s+)?not\s+(?:available|offered|provided)\b",
    r"\brelocation\s+(?:assistance|support|package)?\s*(?:is\s+)?not\s+(?:available|offered|provided)\b",
]

VISA_PATTERNS = [
    r"\bvisa\s+sponsorship\b",
    r"\bsponsor\s+(?:a\s+)?visa\b",
    r"\bwill\s+sponsor\b",
    r"\bopen\s+to\s+sponsorship\b",
    r"\binternational\s+relocation\b",
]

SENIOR_TITLE_PATTERNS = [
    r"\bsenior\b", r"\bsr\.?\b", r"\bstaff\b", r"\bprincipal\b",
    r"\blead\b", r"\barchitect\b", r"\bmanager\b", r"\bdirector\b",
    r"\bvp\b", r"\bhead\s+of\b", r"\bfounding\b", r"\bdistinguished\b",
]

FRESHER_TITLE_PATTERNS = [
    r"\bintern\b", r"\binternship\b", r"\bfresher\b", r"\bnew\s+grad\b",
    r"\bgraduate\b", r"\bentry[\s-]level\b", r"\bjunior\b", r"\bjr\.?\b",
    r"\btrainee\b", r"\bapprentice\b", r"\bassociate\b", r"\bcampus\b",
]

WORD_NUMS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}

# Match candidate experience requirements cleanly (including end-of-line, punctuation,
# word numbers like "Three years of experience", and "2+ years in Python"),
# while ignoring company-history phrases like "12 years of history" or "20 years in business".
YEARS_PATTERNS = [
    re.compile(
        r"\bexperience\s*(?:required)?\s*[:\-–]\s*(\d{1,2})\s*(?:\+|to\s*\d{1,2}|[-–]\s*\d{1,2})?\s*(?:years?|yrs?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bexperience\s+of\s+(\d{1,2})\s*(?:\+|to\s*\d{1,2}|[-–]\s*\d{1,2})?\s*(?:years?|yrs?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:minimum|min\.?|at\s+least)\s+(?:of\s+)?(?:experience\s+of\s+)?(\d{1,2})\s*(?:\+|to\s*\d{1,2}|[-–]\s*\d{1,2})?\s*(?:years?|yrs?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(\d{1,2})\s*(?:\+|to\s*\d{1,2}|[-–]\s*\d{1,2})?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:hands[\s-]on\s+|relevant\s+|work\s+|industry\s+|professional\s+|prior\s+|software\s+|practical\s+)?(?:experience|exp)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(\d{1,2})\+\s*(?:years?|yrs?)\s+(?:in|with|using|building|developing|working)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(one|two|three|four|five|six|seven|eight|nine|ten)\s*\+?\s*(?:years?|yrs?)(?:'|’)?\s+(?:of\s+)?(?:relevant\s+|work\s+|industry\s+|professional\s+|prior\s+)?(?:experience|exp|in\s+|with\s+)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:minimum|min\.?|at\s+least)\s+(one|two|three|four|five|six|seven|eight|nine|ten)\s*\+?\s*(?:years?|yrs?)(?:'|’)?\b",
        re.IGNORECASE,
    ),
]

COMPANY_HISTORY_RE = re.compile(
    r"\b(?:company|we\s+have|our\s+team\s+has|founded|established|serving|in\s+business|of\s+history|of\s+excellence|of\s+heritage|of\s+legacy|track\s+record)\b",
    re.IGNORECASE,
)


def extract_years_required(text: str) -> int | None:
    if not text:
        return None
    matches: list[int] = []
    # Split into sentences/lines so company history in one sentence doesn't mask or fake requirements in another
    for chunk in re.split(r"[\n\r.!?;]+", text):
        c = chunk.strip()
        if not c:
            continue
        c_low = c.lower()
        if COMPANY_HISTORY_RE.search(c) and not re.search(r"\b(?:required|must\s+have|minimum|applicant|candidate|seeking)\b", c, re.IGNORECASE):
            continue
        # "fresher or up to two years" / "up to 2 years" means 0 years minimum required!
        if re.search(r"\b(?:up\s+to\s+(?:\d+|one|two|three|four|five)\s*(?:years?|yrs?)|fresher(?:s)?\s+(?:or|/|and)\s+up\s+to)\b", c_low):
            matches.append(0)
            continue
        for pat in YEARS_PATTERNS:
            for m in pat.finditer(c):
                # Skip matches immediately preceded by "up to"
                prefix = c_low[max(0, m.start() - 10) : m.start()]
                if "up to" in prefix:
                    matches.append(0)
                    continue
                raw_val = m.group(1).lower()
                yrs = WORD_NUMS.get(raw_val) if raw_val in WORD_NUMS else int(raw_val)
                if yrs is not None and 0 < yrs <= 15:
                    matches.append(yrs)
    return min(matches) if matches else None


def classify_seniority(title: str, description: str) -> tuple[str, int | None]:
    title_low = (title or "").lower()
    desc_low = (description or "").lower()
    years = extract_years_required(f"{title}\n{description}")

    # Always let explicit required years override title words so we never show "fresher (8+ yrs)"!
    if years is not None:
        if years >= 5:
            return "senior", years
        if years >= 3:
            return "mid", years
        if years >= 2:
            return "junior", years
        return "fresher", years

    if any(re.search(p, title_low) for p in FRESHER_TITLE_PATTERNS):
        return "fresher", 0

    if any(re.search(p, title_low) for p in SENIOR_TITLE_PATTERNS):
        return "senior", None

    if re.search(r"\b(0\s*-\s*1|0\s*-\s*2|freshers?\s+(?:welcome|can\s+apply)|no\s+prior\s+experience)\b", desc_low):
        return "fresher", 0

    return "unclear", None


def classify_location_eligibility(
    location: str,
    title: str,
    description: str,
    remote_flag: bool,
    visa_flag: bool,
    preferences: dict[str, Any],
) -> tuple[str, str]:
    loc_low = (location or "").lower()
    combined = f"{location}\n{title}\n{description}".lower()
    home_country = str(preferences.get("home_country", "India")).lower()
    preferred_cities = {c.lower() for c in preferences.get("preferred_cities", [])}
    all_india_cities = INDIA_CITIES | preferred_cities

    mentions_india = home_country in loc_low or any(
        re.search(rf"\b{re.escape(city)}\b", loc_low) for city in all_india_cities
    )
    mentions_india_desc = (
        f"remote in {home_country}" in combined
        or f"remote - {home_country}" in combined
        or f"{home_country} remote" in combined
        or f"anywhere in {home_country}" in combined
        or f"based in {home_country}" in combined
    )
    is_remote = remote_flag or "remote" in loc_low or "work from home" in combined or "wfh" in combined
    is_worldwide = any(re.search(p, combined) for p in WORLDWIDE_PATTERNS)

    # Check negated sponsorship BEFORE positive visa patterns so "no visa sponsorship" never counts as sponsorship!
    has_negated_visa = any(re.search(p, combined) for p in NEGATED_VISA_PATTERNS)
    cleaned_for_visa = combined
    for p in NEGATED_VISA_PATTERNS:
        cleaned_for_visa = re.sub(p, " ", cleaned_for_visa)
    is_visa = (bool(visa_flag) and not has_negated_visa) or any(
        re.search(p, cleaned_for_visa) for p in VISA_PATTERNS
    )
    is_region_locked = has_negated_visa or any(re.search(p, combined) for p in REGION_LOCK_PATTERNS)

    # Explicit India match always takes highest priority
    if mentions_india or mentions_india_desc:
        if is_remote:
            return TAG_INDIA_REMOTE, "Remote role open to India"
        return TAG_INDIA_LOCATION, f"Located in {location or home_country.title()}"

    # Check explicit non-India location strings BEFORE generic "worldwide/global" description matches
    non_india_lock = re.search(
        r"\b(united states|usa|us only|u\.s\.|canada|united kingdom|uk only|germany|deutschland|france|netherlands|spain|poland|australia|austria|switzerland|ireland|sweden|norway|denmark|finland|italy|belgium|czech|portugal|israel|senegal|philippines|ukraine|serbia|north macedonia|myanmar|burma|nigeria|kenya|egypt|brazil|mexico|argentina|colombia|latam|emea|singapore|japan|south korea|berlin|munich|münchen|hamburg|frankfurt|stuttgart|cologne|köln|düsseldorf|leipzig|dresden|zurich|zürich|geneva|vienna|wien|dublin|stockholm|oslo|copenhagen|helsinki|prague|warsaw|lisbon|madrid|barcelona|milan|rome|brussels|amsterdam|rotterdam|london|manchester|new york|san francisco|austin|seattle|boston|chicago|los angeles|miami|denver|atlanta|dallas|toronto|vancouver|montreal|paris|lyon|sydney|melbourne|tokyo|seoul|washington)\b",
        loc_low,
    )
    if not non_india_lock and re.search(r"\bremote\s*[\(\-–,/]\s*(?:us|u\.s\.|uk|eu|ca|de|au)\b", loc_low):
        non_india_lock = re.search(r"\b(us|u\.s\.|uk|eu|ca|de|au)\b", loc_low)
    if non_india_lock and not is_visa:
        if is_remote:
            return TAG_REGION_LOCKED, f"Remote listing tied to {non_india_lock.group(0).upper() if len(non_india_lock.group(0)) <= 3 else non_india_lock.group(0).title()}"
        return TAG_REGION_LOCKED, f"On-site/region role in {non_india_lock.group(0).title()}"

    # If explicitly region-locked elsewhere without visa sponsorship
    if is_region_locked and not is_visa:
        return TAG_REGION_LOCKED, "Restricted to another region / work authorization"

    # Worldwide remote (only trust location field or explicit worldwide phrase, NOT generic "global team")
    if is_worldwide and (is_remote or "worldwide" in loc_low or "anywhere" in loc_low):
        return TAG_WORLDWIDE_REMOTE, "Worldwide remote (work from India)"

    # Visa sponsorship requires an explicit sentence in the JD (or visa_flag from API)
    if is_visa:
        visa_sent = ""
        for vp in VISA_PATTERNS:
            visa_sent = find_evidence_sentence(f"{title}\n{description}", vp)
            if visa_sent:
                break
        if visa_sent:
            return TAG_VISA_SPONSORSHIP, f"Visa sponsorship: \"{visa_sent}\""
        if visa_flag:
            return TAG_VISA_SPONSORSHIP, "Source marked visa_sponsorship=true"

    # Catch board footer cues (e.g., "Find Jobs in Germany on Arbeitnow") when not India/worldwide remote
    if re.search(r"\bfind\s+jobs\s+in\s+(?:germany|uk|united\s+kingdom|us|usa|canada|europe|france|netherlands)\b", combined):
        return TAG_REGION_LOCKED, "EU/foreign local job board listing without remote worldwide eligibility"

    if is_remote and not loc_low.strip():
        return TAG_UNCLEAR, "Remote (country restriction not specified — verify before applying)"

    if is_remote:
        return TAG_UNCLEAR, f"Remote ({location}) — verify India eligibility"

    return TAG_UNCLEAR, "Location / remote eligibility unclear"


def _clean_evidence_str(text: str) -> str:
    s = str(text or "").strip()
    s = s.replace("**", "")
    s = re.sub(r"^(?:[\*\•\-–—]\s+)+", "", s)
    return re.sub(r"\s+", " ", s).strip()


def find_evidence_sentence(text: str, pattern: str) -> str:
    """Return the shortest JD sentence/line matching a regex pattern (for transparent verdicts)."""
    if not text:
        return ""
    for chunk in re.split(r"[\n\r!?;]+|(?<!\d)\.(?=\s|$)", text):
        c = _clean_evidence_str(chunk)
        if c and re.search(pattern, c, re.IGNORECASE):
            return c[:160]
    return ""


def _check_institute_restriction(text: str, preferences: dict[str, Any]) -> tuple[str | None, str]:
    user_college = str(preferences.get("institution") or "").lower()
    for m in INSTITUTE_ONLY_RE.finditer(text or ""):
        inst = (m.group(1) or m.group(2) or m.group(3) or "").strip()
        if not inst:
            continue
        inst_low = inst.lower()
        if user_college and inst_low in user_college:
            return None, ""
        sent = find_evidence_sentence(text, re.escape(m.group(0))) or m.group(0)
        return inst, sent
    return None, ""


FEE_SCAM_FLAGS = {"Registration fee", "Security deposit", "Pay for training", "Upfront payment"}
STRONG_SCAM_FLAGS = FEE_SCAM_FLAGS | {
    "Free-mail contact",
    "WhatsApp/Telegram-only",
    "Unrealistic pay",
    "Missing company site",
}


def compute_verdict(
    job: dict[str, Any],
    scam_flags: list[dict[str, str]] | None = None,
) -> dict[str, str]:
    """Single backend source of truth for Apply / Check / Blocked verdicts (used for list, detail, and counts)."""
    flags = scam_flags or []
    if not job.get("is_eligible", True):
        return {
            "verdict": "blocked",
            "verdict_label": "Blocked",
            "verdict_reason": str(job.get("eligibility_reason") or "Failed eligibility gate"),
        }
    if flags:
        flag_names = [str(f.get("flag") or "Scam signal") for f in flags]
        unique_names = list(dict.fromkeys(flag_names))
        has_fee = any(n in FEE_SCAM_FLAGS for n in unique_names)
        strong_count = sum(1 for n in unique_names if n in STRONG_SCAM_FLAGS)
        label_str = ", ".join(unique_names)
        if has_fee or strong_count >= 2:
            return {
                "verdict": "blocked",
                "verdict_label": "Blocked",
                "verdict_reason": f"Scam warning: {label_str}",
            }
        # A single soft/contact flag (e.g. free-mail or WhatsApp alone) is Check, not Blocked.
        return {
            "verdict": "check",
            "verdict_label": "Check",
            "verdict_reason": f"Verify listing: {label_str}",
        }
    if job.get("eligibility_tag") == TAG_UNCLEAR:
        return {
            "verdict": "check",
            "verdict_label": "Check",
            "verdict_reason": str(job.get("eligibility_reason") or "Verify location/eligibility manually"),
        }
    desc_low = str(job.get("description") or "").lower()
    if MIXED_FRESHER_EXP_RE.search(desc_low):
        return {
            "verdict": "check",
            "verdict_label": "Check",
            "verdict_reason": "Mixed seniority: lists multi-year experience AND 'fresher can apply' — verify fit",
        }
    if job.get("years_required") is None and EXTENSIVE_EXP_RE.search(desc_low):
        return {
            "verdict": "check",
            "verdict_label": "Check",
            "verdict_reason": "JD asks for 'extensive experience' without specifying years — verify level",
        }
    score = float(job.get("match_score") or 0.0)
    if score < 45.0:
        return {
            "verdict": "check",
            "verdict_label": "Check",
            "verdict_reason": f"Low skill match ({round(score)}%) — verify role fit manually",
        }
    return {
        "verdict": "apply",
        "verdict_label": "Apply",
        "verdict_reason": str(job.get("eligibility_reason") or "Eligible match"),
    }


def evaluate_eligibility(
    job: dict[str, Any],
    preferences: dict[str, Any],
) -> dict[str, Any]:
    title_str = str(job.get("title", ""))
    desc_str = str(job.get("description", ""))
    combined_str = f"{title_str}\n{desc_str}"
    combined_low = combined_str.lower()
    evidence: list[dict[str, str]] = []

    elig_tag, elig_reason = classify_location_eligibility(
        location=job.get("location", ""),
        title=title_str,
        description=desc_str,
        remote_flag=bool(job.get("remote_flag")),
        visa_flag=bool(job.get("visa_flag")),
        preferences=preferences,
    )
    seniority_tag, years_required = classify_seniority(
        title=title_str,
        description=desc_str,
    )

    exp_level = str(preferences.get("experience_level", "fresher")).lower()
    max_years = int(preferences.get("max_years_required", 2))

    # Off-target non-tech role gate (keeps feed clean for CS/IT/QA/Cyber/Data roles)
    title_low = title_str.lower()
    for rx in _OFF_TARGET_TITLE_RX:
        if rx.search(title_low):
            evidence.append({"rule": "role", "status": "reject", "sentence": f"Title matched off-target role: '{title_str}'"})
            return {
                "eligibility_tag": TAG_OFF_TARGET,
                "eligibility_reason": "Non-technical / off-target role title",
                "seniority_tag": seniority_tag,
                "years_required": years_required,
                "is_eligible": False,
                "evidence": evidence,
            }

    # Hard dealbreaker: security clearance / citizenship / export control
    for rx in _CLEARANCE_RX:
        m = rx.search(combined_low)
        if m:
            sent = find_evidence_sentence(combined_str, rx.pattern) or m.group(0)
            evidence.append({"rule": "clearance", "status": "reject", "sentence": sent})
            return {
                "eligibility_tag": TAG_CLEARANCE_LOCKED,
                "eligibility_reason": f"Dealbreaker: mentions '{m.group(0)}' (usually requires local citizenship)",
                "seniority_tag": seniority_tag,
                "years_required": years_required,
                "is_eligible": False,
                "evidence": evidence,
            }

    # Institute restriction (e.g., "Institute: IIT Bombay Only")
    inst_name, inst_sent = _check_institute_restriction(combined_str, preferences)
    if inst_name:
        evidence.append({"rule": "institute", "status": "reject", "sentence": inst_sent})
        return {
            "eligibility_tag": TAG_INSTITUTE_LOCKED,
            "eligibility_reason": f"Restricted to {inst_name} only",
            "seniority_tag": seniority_tag,
            "years_required": years_required,
            "is_eligible": False,
            "evidence": evidence,
        }

    # Require Master's degree check (Blocked unless user's education includes a Master's)
    user_degree = str(preferences.get("degree") or "").lower()
    has_masters = bool(re.search(r"\b(?:master|m\.?tech|m\.?s\.?|m\.?sc|mba|phd)\b", user_degree))
    if not has_masters:
        for rx in _MASTERS_REQUIRED_RX:
            m = rx.search(combined_low)
            if m:
                sent = find_evidence_sentence(combined_str, rx.pattern) or m.group(0)
                evidence.append({"rule": "degree", "status": "reject", "sentence": sent})
                return {
                    "eligibility_tag": TAG_DEGREE_LOCKED,
                    "eligibility_reason": "Requires a Master's / PhD degree",
                    "seniority_tag": seniority_tag,
                    "years_required": years_required,
                    "is_eligible": False,
                    "evidence": evidence,
                }

    # Language eligibility check (skip non-English postings or required unsupported languages)
    spoken = preferences.get("spoken_languages") or ["English", "Telugu", "Hindi"]
    lang_issue = detect_language_issue(
        title=title_str,
        description=desc_str,
        spoken_languages=spoken,
    )
    if lang_issue:
        evidence.append({"rule": "language", "status": "reject", "sentence": lang_issue})
        return {
            "eligibility_tag": TAG_LANGUAGE_MISMATCH,
            "eligibility_reason": lang_issue,
            "seniority_tag": seniority_tag,
            "years_required": years_required,
            "is_eligible": False,
            "evidence": evidence,
        }

    # Location acceptance check + evidence
    loc_ok = True
    reasons = [elig_reason]
    if elig_tag == TAG_REGION_LOCKED:
        loc_ok = False
        neg_sent = ""
        for pat in NEGATED_VISA_PATTERNS:
            neg_sent = find_evidence_sentence(combined_str, pat)
            if neg_sent:
                break
        evidence.append({"rule": "location", "status": "reject", "sentence": neg_sent or elig_reason})
    elif elig_tag == TAG_INDIA_REMOTE and not preferences.get("include_india_remote", True):
        loc_ok = False
        reasons.append("India remote disabled in preferences")
        evidence.append({"rule": "location", "status": "reject", "sentence": "India remote disabled in preferences"})
    elif elig_tag == TAG_WORLDWIDE_REMOTE and not preferences.get("include_worldwide_remote", True):
        loc_ok = False
        reasons.append("Worldwide remote disabled in preferences")
        evidence.append({"rule": "location", "status": "reject", "sentence": "Worldwide remote disabled in preferences"})
    elif elig_tag == TAG_VISA_SPONSORSHIP and not preferences.get("include_visa_sponsorship", True):
        loc_ok = False
        reasons.append("Visa sponsorship tier disabled in preferences")
        evidence.append({"rule": "location", "status": "reject", "sentence": "Visa sponsorship disabled in preferences"})
    else:
        evidence.append({"rule": "location", "status": "pass", "sentence": elig_reason})

    # Seniority check + evidence
    sen_ok = True
    if exp_level in ("fresher", "intern", "entry"):
        if seniority_tag == "senior":
            sen_ok = False
            reasons.append("Senior/lead role flagged")
            evidence.append({"rule": "seniority", "status": "reject", "sentence": f"Senior title: '{title_str}'"})
        elif years_required is not None and years_required > max_years:
            sen_ok = False
            reasons.append(f"Requires {years_required}+ yrs (above max {max_years})")
            yrs_sent = ""
            for pat in YEARS_PATTERNS:
                yrs_sent = find_evidence_sentence(combined_str, pat.pattern)
                if yrs_sent:
                    break
            evidence.append({"rule": "seniority", "status": "reject", "sentence": yrs_sent or f"Requires {years_required}+ yrs"})
        elif seniority_tag == "fresher":
            evidence.append({"rule": "seniority", "status": "pass", "sentence": "Fresher / entry-level / intern eligible"})
    elif exp_level == "junior" and years_required is not None and years_required > max_years + 2:
        sen_ok = False
        reasons.append(f"Requires {years_required}+ yrs")
        evidence.append({"rule": "seniority", "status": "reject", "sentence": f"Requires {years_required}+ yrs"})

    return {
        "eligibility_tag": elig_tag,
        "eligibility_reason": " • ".join(reasons),
        "seniority_tag": seniority_tag,
        "years_required": years_required,
        "is_eligible": loc_ok and sen_ok,
        "evidence": evidence,
    }
