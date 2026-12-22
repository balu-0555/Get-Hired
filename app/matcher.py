from __future__ import annotations

import re
from collections import Counter
from typing import Any

from app.profile import flatten_skills

# Curated tech/skill vocabulary used to extract skills mentioned in JDs
# for deterministic ATS keyword matching & skill-gap roadmap aggregation.
SKILL_CATALOG: dict[str, list[str]] = {
    "Python": [r"\bpython\b"],
    "JavaScript": [r"\bjavascript\b", r"\bjs\b", r"\bes6\b"],
    "TypeScript": [r"\btypescript\b", r"\bts\b"],
    "Java": [r"\bjava\b"],
    "C": [r"(?<![a-zA-Z0-9_+#])c(?:\s+language|\s+programming|/\s*c\+\+)(?![a-zA-Z0-9_+#])"],
    "C++": [r"(?<![a-zA-Z0-9_])c\+\+(?![a-zA-Z0-9_])", r"\bcpp\b"],
    "C#": [r"(?<![a-zA-Z0-9_])c#(?![a-zA-Z0-9_])", r"\bcsharp\b"],
    "Go": [r"\bgolang\b", r"\bgo\s+(?:developer|engineer|backend|api)\b"],
    "Rust": [r"\brust\b"],
    "SQL": [r"\bsql\b"],
    "HTML": [r"\bhtml5?\b"],
    "CSS": [r"\bcss3?\b", r"\btailwind\b", r"\bsass\b"],
    "React": [r"\breact(?:\.js|js)\b", r"\breact\s+(?:hooks?|native|router|redux|frontend|ui|developer|components?)\b", r"(?:,\s*|/\s*|\band\s+)React\b", r"\bReact(?:\s*,|\s*/|\s+and\s+(?:Node|TypeScript|JavaScript|Redux|Next))"],
    "Next.js": [r"\bnext(?:\.js|js)\b"],
    "Vue": [r"\bvue(?:\.js|js)?\b"],
    "Angular": [r"\bangular\b"],
    "Node.js": [r"\bnode(?:\.js|js)?\b"],
    "Express": [
        r"\bexpress(?:\.js|js)\b",
        r"\bnode(?:\.js|js)?\s*(?:/|,|and)\s*express\b",
        r"\bexpress\s+(?:api|server|backend|framework|middleware)\b",
        r"(?:,\s*|/\s*|\band\s+)Express\b",
        r"\bExpress(?:\s*,|\s*/|\s+and\s+(?:Node|React|MongoDB|PostgreSQL|TypeScript|JavaScript))",
    ],
    "FastAPI": [r"\bfastapi\b"],
    "Django": [r"\bdjango\b"],
    "Flask": [r"\bflask\b"],
    "Spring Boot": [r"\bspring\s*boot\b"],
    "REST API": [r"\brest(?:ful)?\s*apis?\b", r"\brest\b"],
    "GraphQL": [r"\bgraphql\b"],
    "PostgreSQL": [r"\bpostgres(?:ql)?\b"],
    "MySQL": [r"\bmysql\b"],
    "MongoDB": [r"\bmongodb\b", r"\bmongo\b"],
    "Redis": [r"\bredis\b"],
    "SQLite": [r"\bsqlite\b"],
    "Git": [r"\bgit\b"],
    "GitHub": [r"\bgithub\b"],
    "Docker": [r"\bdocker\b", r"\bcontainers?\b"],
    "Kubernetes": [r"\bkubernetes\b", r"\bk8s\b"],
    "AWS": [r"\baws\b", r"\bamazon\s+web\s+services\b"],
    "GCP": [r"\bgcp\b", r"\bgoogle\s+cloud\b"],
    "Azure": [r"\bazure\b"],
    "Linux": [r"\blinux\b", r"\bunix\b"],
    "CI/CD": [r"\bci/?cd\b", r"\bgithub\s+actions\b", r"\bjenkins\b"],
    "Terraform": [r"\bterraform\b"],
    "Pandas": [r"\bpandas\b"],
    "NumPy": [r"\bnumpy\b"],
    "PyTorch": [r"\bpytorch\b"],
    "TensorFlow": [r"\btensorflow\b"],
    "Scikit-learn": [r"\bscikit[\s-]learn\b", r"\bsklearn\b"],
    "Machine Learning": [r"\bmachine\s+learning\b", r"\bml\b"],
    "NLP": [r"\bnlp\b", r"\bnatural\s+language\s+processing\b"],
    "LLMs": [r"\bllms?\b", r"\blarge\s+language\s+models?\b", r"\brag\b", r"\blangchain\b"],
    "Prompt Engineering": [r"\bprompt\s+engineering\b"],
    "Data Structures": [r"\bdata\s+structures?\b", r"\bdsa\b"],
    "Algorithms": [r"\balgorithms?\b"],
    "OOP": [r"\boop\b", r"\bobject[\s-]oriented\b"],
    "DBMS": [r"\bdbms\b", r"\brelational\s+databases?\b"],
    "Testing": [r"\bunit\s+tests?\b", r"\bpytest\b", r"\bjest\b", r"\bplaywright\b", r"\bselenium\b"],
    "Playwright": [r"\bplaywright\b"],
    "Selenium WebDriver": [r"\bselenium\b"],
    "Pytest": [r"\bpytest\b"],
    "Postman": [r"\bpostman\b"],
    "REST API Testing": [r"\bapi\s+testing\b", r"\brest\s+api\s+testing\b"],
    "Page Object Model": [r"\bpage\s+object\s+model\b", r"\bpom\b"],
    "Regression Testing": [r"\bregression\s+test(?:ing|s)?\b"],
    "Smoke Testing": [r"\bsmoke\s+test(?:ing|s)?\b"],
    "End-to-End Testing": [r"\bend[\s-]to[\s-]end\s+(?:test(?:ing|s)?|automation|qa|checks?)\b", r"\be2e\s+(?:test(?:ing|s)?|automation|suite|framework)\b"],
    "Cross-Browser Testing": [r"\bcross[\s-]browser\b"],
    "Allure Report": [r"\ballure\b"],
    "BrowserStack": [r"\bbrowserstack\b"],
    "LambdaTest": [r"\blambdatest\b"],
    "Jira": [r"\bjira\b"],
    "SDLC": [r"\bsdlc\b"],
    "STLC": [r"\bstlc\b"],
    "Agile": [r"\bagile\b", r"\bscrum\b"],
    "Wazuh": [r"\bwazuh\b"],
    "Splunk": [r"\bsplunk\b"],
    "SIEM": [r"\bsiem\b"],
    "Burp Suite": [r"\bburp\s*suite\b", r"\bburp\b"],
    "Nmap": [r"\bnmap\b"],
    "Metasploit": [r"\bmetasploit\b"],
    "Nessus": [r"\bnessus\b"],
    "OWASP ZAP": [r"\bowasp\s+zap\b", r"\bzap\b"],
    "OWASP Top 10": [r"\bowasp\b"],
    "Wireshark": [r"\bwireshark\b"],
    "Gobuster": [r"\bgobuster\b"],
    "FFUF": [r"\bffuf\b"],
    "MITRE ATT&CK": [r"\bmitre\s+att&ck\b", r"\bmitre\b"],
    "Vulnerability Assessment": [r"\bvulnerability\s+assessment\b", r"\bvapt\b"],
    "Incident Response": [r"\bincident\s+response\b"],
    "Kali Linux": [r"\bkali\b"],
    "Log Analysis": [r"\blog\s+analysis\b"],
    "BigQuery": [r"\bbigquery\b"],
    "Apache Airflow": [r"\bairflow\b"],
    "Apache Kafka": [r"\bkafka\b"],
    "PySpark": [r"\bpyspark\b", r"\bspark\b"],
    "Delta Lake": [r"\bdelta\s+lake\b"],
    "Parquet": [r"\bparquet\b"],
    "Pydantic": [r"\bpydantic\b"],
    "Streamlit": [r"\bstreamlit\b"],
    "Generative AI": [r"\bgenerative\s+ai\b", r"\bgen\s*ai\b"],
    "Microsoft Excel": [
        r"\bmicrosoft\s+excel\b",
        r"\bms[\s\-]?excel\b",
        r"\bexcel\s+(?:sheets?|formulas?|macros?|pivot|vlookup|xlookup|dashboards?|spreadsheets?|skills?|proficiency)\b",
        r"(?:,\s*|/\s*)Excel(?:\s*,|\s*/|\s+and\b|\s*\.|$)",
    ],
    "Microsoft Word": [r"\bmicrosoft\s+word\b", r"\bms\s+word\b"],
    "Microsoft PowerPoint": [r"\bpowerpoint\b", r"\bms\s+powerpoint\b"],
    "Microsoft Office": [r"\bmicrosoft\s+office\b", r"\bms\s+office\b", r"\boffice\s+365\b"],
    "Power BI": [r"\bpower\s*bi\b"],
    "Tableau": [r"\btableau\b"],
    "Figma": [r"\bfigma\b"],
    "WebSockets": [r"\bwebsockets?\b"],
    "Kafka": [r"\bkafka\b"],
    "Celery": [r"\bcelery\b"],
    "Bash": [r"\bbash\b", r"\bshell\s+scripting\b"],
    "Unit Testing": [r"\bunit\s+test(?:ing|s)?\b"],
    "Cloud Grid": [r"\bsaucelabs\b", r"\bsauce\s+labs\b"],
    "Data Quality": [r"\bdata\s+quality\b"],
    "TCP/IP": [r"\btcp/?ip\b"],
    "DNS": [r"\bdns\b"],
    "TLS": [r"\btls\b", r"\bssl\b"],
    "SQLAlchemy": [r"\bsqlalchemy\b"],
    "Plotly": [r"\bplotly\b"],
    "ETL": [r"\betl\b", r"\belt\b"],
    "Data Pipeline": [r"\bdata\s+pipelines?\b"],
    "Data Warehousing": [r"\bdata\s+warehous(?:e|ing)\b", r"\bsnowflake\b", r"\bredshift\b", r"\bdatabricks\b"],
    "Snowflake": [r"\bsnowflake\b"],
    "Databricks": [r"\bdatabricks\b"],
    "Power Automate": [r"\bpower\s+automate\b"],
    "Google Sheets": [r"\bgoogle\s+sheets?\b"],
    "Looker": [r"\blooker\b"],
    "dbt": [r"\bdbt\b"],
    "Airbyte": [r"\bairbyte\b"],
    "Cypress": [r"\bcypress\b"],
    "Appium": [r"\bappium\b"],
    "JMeter": [r"\bjmeter\b"],
    "Load Testing": [r"\bload\s+test(?:ing|s)?\b", r"\bk6\b"],
    "Cucumber": [r"\bcucumber\b", r"\bbdd\b", r"\bgherkin\b"],
    "TestRail": [r"\btestrail\b"],
    "Zephyr": [r"\bzephyr\b"],
    "Jenkins": [r"\bjenkins\b"],
    "GitLab CI": [r"\bgitlab\s*ci\b"],
    "Azure DevOps": [r"\bazure\s+devops\b"],
    "CrowdStrike": [r"\bcrowdstrike\b"],
    "Microsoft Sentinel": [r"\bsentinel\b"],
    "QRadar": [r"\bqradar\b"],
    "EDR": [r"\bedr\b", r"\bxdr\b"],
    "SOC": [r"\bsoc\b", r"\bsecurity\s+operations\b"],
    "IAM": [r"\biam\b", r"\bactive\s+directory\b", r"\bokta\b", r"\brbac\b"],
    "Firewall": [r"\bfirewalls?\b", r"\bpalo\s+alto\b", r"\bfortinet\b", r"\bsophos\b"],
    "ISO 27001": [r"\biso\s*27001\b"],
    "GDPR": [r"\bgdpr\b"],
    "HIPAA": [r"\bhipaa\b"],
    "NIST": [r"\bnist\b"],
    "Redis": [r"\bredis\b"],
    "Elasticsearch": [r"\belasticsearch\b", r"\belk\b", r"\bkibana\b"],
    "Nginx": [r"\bnginx\b"],
    "Ruby": [r"\bruby\b", r"\brails\b"],
    "PHP": [r"\bphp\b", r"\blaravel\b"],
    "Kotlin": [r"\bkotlin\b"],
    "Swift": [r"\bswift\b"],
    "Flutter": [r"\bflutter\b"],
    "React Native": [r"\breact\s+native\b"],
    "Tailwind CSS": [r"\btailwind(?:\s*css)?\b"],
    "Redux": [r"\bredux\b"],
    "Prisma": [r"\bprisma\b"],
    "NestJS": [r"\bnestjs\b", r"\bnest\.js\b"],
    "Microservices": [r"\bmicroservices?\b"],
    "OAuth": [r"\boauth2?\b", r"\bjwt\b", r"\bsso\b"],
    "OpenAI API": [r"\bopenai\b", r"\bgpt-?4\b"],
    "LangChain": [r"\blangchain\b", r"\blanggraph\b"],
    "Hugging Face": [r"\bhugging\s*face\b"],
    "Vector DB": [r"\bpinecone\b", r"\bchroma(?:db)?\b", r"\bqdrant\b", r"\bpgvector\b"],
    "Computer Vision": [r"\bcomputer\s+vision\b", r"\bopencv\b"],
    "R": [r"\br\s+(?:programming|language|studio)\b"],
    "Scala": [r"\bscala\b"],
    "MATLAB": [r"\bmatlab\b"],
    "SAS": [r"\bsas\b"],
    "Confluence": [r"\bconfluence\b"],
    "Notion": [r"\bnotion\b"],
    "Slack": [r"\bslack\b"],
    "Communication": [r"\bcommunication\s+skills?\b"],
    "Problem Solving": [r"\bproblem[\s-]solving\b"],
    # Embedded / Hardware / Systems / Robotics (prevents false matches on unrelated engineering roles!)
    "Embedded Systems": [r"\bembedded\s+systems?\b", r"\bembedded\s+(?:software|engineer|linux|c)\b"],
    "UART": [r"\buart\b"],
    "I2C": [r"\bi2c\b"],
    "SPI": [r"\bspi\b"],
    "CAN Bus": [r"\bcan\s+bus\b", r"\buart,\s*can\b"],
    "Robotics": [r"\brobotics?\b", r"\bros2?\b"],
    "Firmware": [r"\bfirmware\b"],
    "RTOS": [r"\brtos\b", r"\bfreertos\b"],
    "PX4 / ArduPilot": [r"\bpx4\b", r"\bardupilot\b", r"\bmavlink\b"],
    "FPGA / Verilog": [r"\bfpga\b", r"\bverilog\b", r"\bvhdl\b"],
    "RF / Radio Systems": [r"\brf\b", r"\bradio\s+links?\b", r"\bdatalink\b"],
    "Hardware Debugging": [r"\bmultimeter\b", r"\boscilloscope\b", r"\bpca?b\s+design\b", r"\bschematics?\b"],
}


# Precompile all skill patterns ONCE at module load so extract_skills_from_text never thrashes Python's 512-entry re cache
_CASE_SENSITIVE_SKILLS = {"React", "Microsoft Excel", "Express"}
_SKILL_RX: list[tuple[str, bool, list[re.Pattern[str]]]] = []
for _skill, _patterns in SKILL_CATALOG.items():
    if _skill in _CASE_SENSITIVE_SKILLS:
        _compiled = [
            re.compile(_p, 0 if ("React" in _p or "Excel" in _p or "Express" in _p) else re.IGNORECASE)
            for _p in _patterns
        ]
        _SKILL_RX.append((_skill, True, _compiled))
    else:
        _combined = "(?:" + "|".join(_patterns) + ")"
        _SKILL_RX.append((_skill, False, [re.compile(_combined)]))


def extract_skills_from_text(text: str) -> list[str]:
    raw = text or ""
    if not raw:
        return []
    low = raw.lower()
    found: list[str] = []
    for skill, is_cs, rxs in _SKILL_RX:
        hay = raw if is_cs else low
        if any(rx.search(hay) for rx in rxs):
            found.append(skill)
    return found


_NICE_HEADER_RE = re.compile(
    r"(?:nice[\s-]to[\s-]have|preferred(?:\s+qualifications|\s+skills)?|bonus(?:\s+skills|\s+points)?|good\s+to\s+have|added\s+advantage|plus\s*[:\-]|optional|desirable)",
    re.IGNORECASE,
)
_REQ_HEADER_RE = re.compile(
    r"(?:required(?:\s+skills|\s+qualifications)?|must[\s-]have|requirements|qualifications(?:\s+and\s+skills)?|what\s+you(?:'ll|\s+will)?\s+bring|minimum\s+qualifications|who\s+you\s+are|skills\s+required)",
    re.IGNORECASE,
)


def split_jd_requirements(text: str) -> dict[str, list[str]]:
    """Split a JD into Required/Must-Have vs Nice-to-Have/Bonus skill lists."""
    raw = str(text or "")
    if not raw.strip():
        return {"must_have": [], "nice_to_have": []}

    # Check sentence/chunk-level cues (handles both plain text and flattened JDs!)
    chunks = re.split(r"(?:\n+|\.\s+|\*\s+|•\s+)", raw)
    must_text: list[str] = []
    nice_text: list[str] = []
    mode = "must"

    for chunk in chunks:
        c = chunk.strip()
        if not c:
            continue
        if _NICE_HEADER_RE.search(c):
            mode = "nice"
            nice_text.append(c)
            continue
        if _REQ_HEADER_RE.search(c):
            mode = "must"
            must_text.append(c)
            continue
        if re.search(r"\b(?:is\s+a\s+plus|will\s+be\s+an?\s+(?:added\s+)?advantage|bonus|nice\s+to\s+have|good\s+to\s+have|preferred|optional)\b", c, re.IGNORECASE):
            nice_text.append(c)
        elif mode == "nice":
            nice_text.append(c)
        else:
            must_text.append(c)

    nice_skills = extract_skills_from_text(" ".join(nice_text))
    nice_low = {s.lower() for s in nice_skills}
    must_skills = [s for s in extract_skills_from_text(" ".join(must_text)) if s.lower() not in nice_low]
    return {"must_have": must_skills, "nice_to_have": nice_skills}


def match_job_to_profile(job: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    title = job.get("title", "")
    description = job.get("description", "")
    full_text = f"{title}\n{description}"
    title_low = title.lower()

    user_skills = flatten_skills(profile)
    user_skills_low = {s.lower() for s in user_skills}

    jd_skills = extract_skills_from_text(full_text)
    matched: list[str] = []
    missing: list[str] = []

    for skill in jd_skills:
        if skill.lower() in user_skills_low:
            matched.append(skill)
        else:
            missing.append(skill)

    # Also check any custom skills in user's profile not in catalog
    catalog_low = {k.lower() for k in SKILL_CATALOG}
    matched_low = {m.lower() for m in matched}
    for skill in user_skills:
        sl = skill.lower()
        if sl not in catalog_low and sl not in matched_low:
            if re.search(rf"\b{re.escape(sl)}\b", full_text.lower()):
                matched.append(skill)
                matched_low.add(sl)

    # Multi-track role scoring
    role_tracks = profile.get("role_tracks") or []
    best_track_id = ""
    best_track_name = "General"
    best_track_score = -1.0

    for track in role_tracks:
        t_id = str(track.get("id", ""))
        t_name = str(track.get("name", t_id))
        keywords = [str(k).lower() for k in track.get("title_keywords", [])]
        core = [str(c).lower() for c in track.get("core_skills", [])]

        kw_hits = sum(1 for kw in keywords if kw in title_low)
        jd_low = {s.lower() for s in jd_skills}
        core_hits = sum(1 for c in core if c in jd_low)
        score = kw_hits * 2.5 + core_hits * 1.0

        if score > best_track_score:
            best_track_score = score
            best_track_id = t_id
            best_track_name = t_name

    # Deterministic skill coverage score (0–100) — conservative on sparse JDs so 4/4 never screams 100%!
    total_jd = len(matched) + len(missing)
    if total_jd > 0:
        skill_ratio = len(matched) / total_jd
        track_bonus = 10 if best_track_score >= 2.5 else 0
        raw_score = skill_ratio * 90 + track_bonus
        if len(matched) <= 2:
            raw_score = min(raw_score, 45.0)
        elif total_jd <= 2:
            raw_score = min(raw_score, 58.0)
        elif total_jd <= 4:
            raw_score = min(raw_score, 78.0)
        elif total_jd <= 5:
            raw_score = min(raw_score, 88.0)
        if len(missing) > len(matched):
            raw_score = min(raw_score, 59.0)
        match_score = round(raw_score, 1)
    else:
        match_score = 30.0 if best_track_score >= 2.5 else 15.0

    match_score = min(100.0, max(0.0, match_score))

    return {
        "best_track_id": best_track_id,
        "best_track_name": best_track_name,
        "match_score": match_score,
        "matched_skills": matched,
        "missing_skills": missing,
    }


def compute_skill_gaps(jobs: list[dict[str, Any]], top_n: int = 20) -> list[dict[str, Any]]:
    counter: Counter[str] = Counter()
    track_map: dict[str, Counter[str]] = {}
    total_jobs = len(jobs)

    for job in jobs:
        track = job.get("best_track_name") or "General"
        for skill in job.get("missing_skills", []):
            counter[skill] += 1
            track_map.setdefault(skill, Counter())[track] += 1

    results = []
    for skill, count in counter.most_common(top_n):
        top_tracks = [t for t, _ in track_map[skill].most_common(3)]
        pct = round((count / total_jobs) * 100, 1) if total_jobs else 0.0
        results.append({
            "skill": skill,
            "count": count,
            "percent_of_jobs": pct,
            "top_tracks": top_tracks,
        })
    return results
