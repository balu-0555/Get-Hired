from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app import config, main
from app.db import init_db
from app.eligibility import (
    TAG_CLEARANCE_LOCKED,
    TAG_INDIA_LOCATION,
    TAG_INDIA_REMOTE,
    TAG_LANGUAGE_MISMATCH,
    TAG_REGION_LOCKED,
    TAG_VISA_SPONSORSHIP,
    TAG_WORLDWIDE_REMOTE,
    evaluate_eligibility,
)
from app.matcher import compute_skill_gaps, match_job_to_profile
from app.profile import load_profile
from app.resume_pdf import generate_tailored_pdf


def _prefs() -> dict:
    return {
        "experience_level": "fresher",
        "max_years_required": 1,
        "home_country": "India",
        "preferred_cities": ["Bengaluru", "Hyderabad", "Pune"],
        "include_india_remote": True,
        "include_worldwide_remote": True,
        "include_visa_sponsorship": True,
        "spoken_languages": ["English", "Telugu", "Hindi"],
    }


def _fixture_profile() -> dict:
    """Self-contained fixture profile so tests always pass on a fresh clone without private data/profile.yaml."""
    return {
        "identity": {
            "full_name": "Test Candidate",
            "email": "test@example.com",
            "phone": "+91 90000 00000",
            "location": "Hyderabad, India",
            "linkedin": "https://linkedin.com/in/test-candidate",
            "github": "https://github.com/test-candidate",
            "summary": "Fresher CS graduate.",
        },
        "preferences": _prefs(),
        "skills": {
            "languages": ["Python", "TypeScript", "JavaScript", "SQL"],
            "qa_and_testing": ["Playwright", "Pytest", "Postman"],
            "databases_and_cloud": ["PostgreSQL", "Docker", "Git"],
            "frameworks_and_apis": ["FastAPI", "React", "REST API"],
        },
        "role_tracks": [
            {
                "id": "qa",
                "name": "QA / Test Automation Engineer",
                "title_keywords": ["qa", "test", "automation", "playwright", "intern"],
                "core_skills": ["Playwright", "TypeScript", "Pytest", "Postman", "SQL"],
                "summary_angle": "Fresher focused on Playwright E2E and API testing.",
            },
            {
                "id": "backend",
                "name": "Backend / Python Developer",
                "title_keywords": ["backend", "python", "fastapi", "api", "developer"],
                "core_skills": ["Python", "FastAPI", "PostgreSQL", "SQL", "Docker"],
                "summary_angle": "Fresher building Python APIs.",
            },
        ],
        "education": [
            {"degree": "B.Tech CS", "institution": "Test College", "year": "2022–2026", "score": "8.2/10.0"}
        ],
        "experience": [
            {
                "role": "QA Intern",
                "company": "DemoCorp",
                "duration": "2026",
                "tracks": ["qa"],
                "bullets": ["Built automated Playwright tests."],
            }
        ],
        "projects": [
            {
                "name": "Test Suite",
                "tech": ["Playwright", "TypeScript", "Pytest"],
                "tracks": ["qa"],
                "link": "https://github.com/test-candidate/suite",
                "bullets": ["Created cross-browser E2E tests."],
            }
        ],
        "certifications": [
            {"name": "Playwright 101", "tracks": ["qa"]},
        ],
    }


def test_eligibility_india_location_fresher():
    res = evaluate_eligibility(
        {
            "title": "Software Engineer Intern",
            "location": "Bengaluru, India",
            "description": "Freshers welcome. Build APIs with Python and SQL.",
            "remote_flag": False,
            "visa_flag": False,
        },
        _prefs(),
    )
    assert res["eligibility_tag"] == TAG_INDIA_LOCATION
    assert res["seniority_tag"] == "fresher"
    assert res["is_eligible"] is True


def test_eligibility_india_remote():
    res = evaluate_eligibility(
        {
            "title": "Junior Python Developer",
            "location": "Remote - India",
            "description": "0-1 years experience in FastAPI.",
            "remote_flag": True,
            "visa_flag": False,
        },
        _prefs(),
    )
    assert res["eligibility_tag"] == TAG_INDIA_REMOTE
    assert res["is_eligible"] is True


def test_eligibility_worldwide_remote():
    res = evaluate_eligibility(
        {
            "title": "Graduate Backend Engineer",
            "location": "Worldwide",
            "description": "Work from anywhere. Python and PostgreSQL.",
            "remote_flag": True,
            "visa_flag": False,
        },
        _prefs(),
    )
    assert res["eligibility_tag"] == TAG_WORLDWIDE_REMOTE
    assert res["is_eligible"] is True


def test_eligibility_visa_sponsorship():
    res = evaluate_eligibility(
        {
            "title": "Junior Developer",
            "location": "Berlin, Germany",
            "description": "Visa sponsorship and relocation support provided.",
            "remote_flag": False,
            "visa_flag": True,
        },
        _prefs(),
    )
    assert res["eligibility_tag"] == TAG_VISA_SPONSORSHIP
    assert res["is_eligible"] is True


def test_eligibility_region_locked_and_senior_rejected():
    res = evaluate_eligibility(
        {
            "title": "Senior Backend Engineer",
            "location": "Remote - US Only",
            "description": "Must be located in the US. 6+ years of experience required.",
            "remote_flag": True,
            "visa_flag": False,
        },
        _prefs(),
    )
    assert res["eligibility_tag"] == TAG_REGION_LOCKED
    assert res["seniority_tag"] == "senior"
    assert res["is_eligible"] is False


def test_eligibility_language_mismatch_filtered():
    # French posting
    res_fr = evaluate_eligibility(
        {
            "title": "Développeur Python Junior (H/F)",
            "location": "Remote",
            "description": "Nous recherchons un développeur pour rejoindre notre équipe. Vos missions: Python, SQL.",
            "remote_flag": True,
        },
        _prefs(),
    )
    assert res_fr["eligibility_tag"] == TAG_LANGUAGE_MISMATCH
    assert res_fr["is_eligible"] is False

    # Regional language required in South India
    res_ta = evaluate_eligibility(
        {
            "title": "QA Engineer",
            "location": "Chennai, India",
            "description": "Fluent in Tamil required for client calls. Playwright testing.",
            "remote_flag": False,
        },
        _prefs(),
    )
    assert res_ta["eligibility_tag"] == TAG_LANGUAGE_MISMATCH
    assert res_ta["is_eligible"] is False

    # Sparse 2-skill JD should not falsely claim 100% match
    profile = _fixture_profile()
    sparse = match_job_to_profile({"title": "Python Intern", "description": "Use Python and SQL."}, profile)
    assert sparse["match_score"] < 80.0


def test_auterion_clearance_and_embedded_regression():
    from app.sources.base import strip_html

    # Double-escaped HTML should be fully stripped
    assert strip_html("&lt;p&gt;Hello &lt;b&gt;World&lt;/b&gt;&lt;/p&gt;") == "Hello World"

    job = {
        "title": "Forward Deployed Engineer",
        "location": "Munich",
        "description": (
            "Build software in modern C++ and Python on Linux and Docker. "
            "Get systems working end to end. UART, CAN, I2C, SPI, PX4, MAVLink. "
            "Eligibility for German security clearance (Sicherheitsüberprüfung)."
        ),
        "remote_flag": False,
        "visa_flag": False,
    }
    elig = evaluate_eligibility(job, _prefs())
    assert elig["eligibility_tag"] == TAG_CLEARANCE_LOCKED
    assert elig["is_eligible"] is False

    profile = _fixture_profile()
    m = match_job_to_profile(job, profile)
    assert "End-to-End Testing" not in m["matched_skills"]
    assert "C++" in m["missing_skills"]
    assert "UART" in m["missing_skills"]
    assert m["match_score"] < 55.0


def test_negated_visa_and_experience_edge_cases():
    from app.matcher import extract_skills_from_text

    # 1. "We offer no visa sponsorship" must NEVER be classified as visa_sponsorship
    res_no_visa = evaluate_eligibility(
        {
            "title": "Software Engineer",
            "location": "New York, US",
            "description": "We offer no visa sponsorship for this position.",
            "remote_flag": False,
            "visa_flag": False,
        },
        _prefs(),
    )
    assert res_no_visa["eligibility_tag"] == TAG_REGION_LOCKED
    assert res_no_visa["is_eligible"] is False

    # 2. Experience limits before punctuation or end of line must be caught
    res_exp_range = evaluate_eligibility(
        {
            "title": "Python Developer",
            "location": "Hyderabad, India",
            "description": "Experience: 3-5 years",
            "remote_flag": False,
        },
        _prefs(),
    )
    assert res_exp_range["years_required"] == 3
    assert res_exp_range["is_eligible"] is False

    res_exp_min = evaluate_eligibility(
        {
            "title": "Backend Engineer",
            "location": "Bengaluru, India",
            "description": "Minimum experience of 4 years.",
            "remote_flag": False,
        },
        _prefs(),
    )
    assert res_exp_min["years_required"] == 4
    assert res_exp_min["is_eligible"] is False

    # 3. Company history must NOT falsely reject a fresher-friendly posting
    res_company_hist = evaluate_eligibility(
        {
            "title": "Software Engineer",
            "location": "Hyderabad, India",
            "description": "Our company has 12 years of history. Freshers welcome.",
            "remote_flag": False,
        },
        _prefs(),
    )
    assert res_company_hist["years_required"] == 0
    assert res_company_hist["is_eligible"] is True

    # 4. Ordinary English words must NOT invent skills
    false_skills = extract_skills_from_text(
        "We want teammates who excel in a team, react quickly under pressure, and express your ideas clearly."
    )
    assert "Microsoft Excel" not in false_skills
    assert "React" not in false_skills
    assert "Express" not in false_skills

    # 5. Real tech mentions MUST still be extracted
    real_skills = extract_skills_from_text(
        "Experience with Python, React.js, Node.js/Express, and MS Excel dashboards."
    )
    assert "Python" in real_skills
    assert "React" in real_skills
    assert "Express" in real_skills
    assert "Microsoft Excel" in real_skills


def test_matcher_and_skill_gaps():
    profile = _fixture_profile()
    job1 = {
        "title": "Junior QA Automation Engineer",
        "description": "We use Playwright, TypeScript, Pytest, Docker, Kubernetes, and AWS.",
    }
    job2 = {
        "title": "QA Intern",
        "description": "Looking for Playwright, SQL, Redis, and Kubernetes familiarity.",
    }
    m1 = match_job_to_profile(job1, profile)
    m2 = match_job_to_profile(job2, profile)
    assert m1["best_track_id"] == "qa"
    assert "Playwright" in m1["matched_skills"]
    assert "Kubernetes" in m1["missing_skills"]
    assert m1["match_score"] > 0

    gaps = compute_skill_gaps([{**job1, **m1}, {**job2, **m2}])
    assert gaps[0]["skill"] == "Kubernetes"
    assert gaps[0]["count"] == 2


def test_pdf_generation_and_import_and_split(tmp_path: Path, monkeypatch):
    from app.matcher import split_jd_requirements
    from app.resume_import import extract_resume_facts_from_pdf

    monkeypatch.setattr("app.resume_pdf.EXPORTS_DIR", tmp_path)
    profile = _fixture_profile()
    job = {
        "id": 99,
        "title": "Python Backend Intern",
        "company": "Acme Corp",
        "best_track_id": "qa",
        "matched_skills": ["Python", "FastAPI", "SQL"],
    }
    pdf_path = generate_tailored_pdf(job, profile, track_id="qa", overrides={"template": "minimal"})
    assert pdf_path.exists()
    pdf_bytes = pdf_path.read_bytes()
    assert pdf_bytes.startswith(b"%PDF")

    extracted = extract_resume_facts_from_pdf(pdf_bytes)
    assert extracted["page_count"] == 1
    assert "Python" in extracted["skills"]

    reqs = split_jd_requirements(
        "Required Skills: Python, SQL, PostgreSQL.\n"
        "Nice-to-have: Docker, Kubernetes, AWS is a plus."
    )
    assert "Python" in reqs["must_have"]
    assert "SQL" in reqs["must_have"]
    assert "Docker" in reqs["nice_to_have"]
    assert "Kubernetes" in reqs["nice_to_have"]


def test_fresher_meta_scam_flags_and_evidence():
    from app.fresher_meta import extract_fresher_meta

    jd = (
        "Hiring 2025 and 2026 batch CSE/IT/AI & DS graduates. "
        "Minimum CGPA 7.5 with no active backlogs. "
        "Stipend: ₹15,000 per month. 2 years service bond applies. "
        "Note: Registration fee of Rs 500 required."
    )
    meta = extract_fresher_meta("Software Intern", jd)
    assert "2025" in meta["passout_years"]
    assert "2026" in meta["passout_years"]
    assert meta["cgpa_cutoff"] == "CGPA ≥ 7.5"
    assert "CSE" in meta["branches"]
    assert meta["backlogs"] == "No active backlogs"
    assert "15,000" in meta["compensation"]
    assert meta["service_bond"]
    assert any(f["flag"] == "Registration fee" for f in meta["scam_flags"])

    # Negated fee should NOT trigger scam flag
    clean_meta = extract_fresher_meta("QA Intern", "Zero registration fee. No bond.")
    assert clean_meta["scam_flags"] == []
    assert clean_meta["service_bond"] == ""

    # Eligibility evidence must include exact sentence behind reject verdict
    ev = evaluate_eligibility(
        {
            "title": "Python Developer",
            "location": "Hyderabad, India",
            "description": "Experience: 3-5 years required in production APIs.",
        },
        _prefs(),
    )
    assert ev["is_eligible"] is False
    assert any("Experience: 3-5 years" in item["sentence"] for item in ev["evidence"])


def test_claude_audit_regressions(tmp_path: Path, monkeypatch):
    import asyncio
    from app.fresher_meta import extract_fresher_meta
    from app.ollama_client import generate_tailored_summary

    # 1. Negated visa / relocation must NOT count as sponsorship
    for phrase in [
        "Unable to provide visa sponsorship for this role.",
        "No relocation assistance is offered.",
    ]:
        res = evaluate_eligibility(
            {"title": "Software Engineer", "location": "Austin, US", "description": phrase},
            _prefs(),
        )
        assert res["eligibility_tag"] == TAG_REGION_LOCKED, f"Failed for: {phrase}"
        assert res["is_eligible"] is False

    # 2. "2+ years in Python" and "Three years of experience" must fail fresher limit (max_years=1)
    for phrase, expected_yrs in [
        ("Requires 2+ years in Python.", 2),
        ("Three years of experience required.", 3),
    ]:
        res = evaluate_eligibility(
            {"title": "Backend Engineer", "location": "Hyderabad, India", "description": phrase},
            _prefs(),
        )
        assert res["years_required"] == expected_yrs, f"Failed for: {phrase}"
        assert res["is_eligible"] is False

    # 3. Negated deposit & engineering product fee module must NOT trigger scam warnings
    assert extract_fresher_meta("QA Intern", "We do not ask for any security deposit.")["scam_flags"] == []
    assert extract_fresher_meta("Backend Intern", "Build the application fee processing module.")["scam_flags"] == []

    # 4. "2 year bond" and "Minimum 7.5 CGPA" must be caught; "99% uptime" must NOT become academic cutoff
    m_bond = extract_fresher_meta("Developer", "2 year bond applies. Minimum 7.5 CGPA required.")
    assert "2 year bond" in m_bond["service_bond"].lower()
    assert m_bond["cgpa_cutoff"] == "CGPA ≥ 7.5"
    assert extract_fresher_meta("SRE", "Maintain 99% uptime across services.")["cgpa_cutoff"] == ""

    # 5. Summary fallback must NEVER invent internship/project experience when profile has none
    empty_profile = {"identity": {}, "education": [{"degree": "B.Tech CS"}], "skills": {"languages": ["Python"]}, "experience": [], "projects": []}
    summary, used_ollama = asyncio.run(generate_tailored_summary({"title": "Intern"}, empty_profile, use_ollama=False))
    assert used_ollama is False
    assert "internship" not in summary.lower()
    assert "project" not in summary.lower()

    # 6. API security & validation: bad profile value -> 422, broken PDF -> 400, bad Host -> 400, same URL manual jobs stay distinct
    db_file = tmp_path / "audit.db"
    monkeypatch.setattr(config, "DB_PATH", db_file)
    monkeypatch.setattr("app.db.DB_PATH", db_file)
    init_db(db_file)
    with TestClient(main.app) as client:
        # Invalid max_years_required rejected before corrupting profile.yaml
        r = client.put("/api/profile", json={"preferences": {"max_years_required": "abc"}})
        assert r.status_code == 422

        # Broken PDF returns 400, not 500
        r = client.post("/api/profile/import-pdf", files={"file": ("broken.pdf", b"not a valid pdf", "application/pdf")})
        assert r.status_code == 400

        # Untrusted Host header blocked by TrustedHostMiddleware
        r = client.get("/api/health", headers={"host": "evil.example.com"})
        assert r.status_code == 400

        # Multiple manual jobs sharing one portal URL must NOT overwrite each other
        for title in ["QA Intern", "Backend Intern", "Data Intern", "Cyber Intern"]:
            r = client.post(
                "/api/jobs/manual",
                json={"title": title, "company": "Acme", "location": "Hyderabad, India", "url": "https://careers.acme.com/apply"},
            )
            assert r.status_code == 200
        r = client.get("/api/jobs")
        assert len(r.json()["jobs"]) == 4


def test_profile_wipe_and_second_audit_regressions(tmp_path: Path, monkeypatch):
    from app.fresher_meta import extract_fresher_meta
    from app.matcher import extract_skills_from_text

    # 1. "Experience of 3+ years." must fail fresher filter
    res_exp = evaluate_eligibility(
        {"title": "Software Engineer", "location": "Hyderabad, India", "description": "Experience of 3+ years."},
        _prefs(),
    )
    assert res_exp["years_required"] == 3
    assert res_exp["is_eligible"] is False

    # 2. "Candidates must pay a fee of Rs. 5000 before joining" -> scam warning, NEVER shown as pay!
    m_scam = extract_fresher_meta("Trainee", "Candidates must pay a fee of Rs. 5000 before joining.")
    assert any(f["flag"] == "Upfront payment" for f in m_scam["scam_flags"])
    assert m_scam["compensation"] == ""

    # 3. "You must sign a bond for 2 years" caught
    m_bond = extract_fresher_meta("Developer", "You must sign a bond for 2 years.")
    assert "bond for 2 years" in m_bond["service_bond"].lower()

    # 4. "60% or above" caught as cutoff (while "99% uptime" stays empty)
    assert extract_fresher_meta("Fresher", "60% or above required.")["cgpa_cutoff"] == "60%+"
    assert extract_fresher_meta("SRE", "99% uptime SLA required.")["cgpa_cutoff"] == ""

    # 5. "Express" caught in plain skills list, while "express your ideas" stays ignored
    assert "Express" in extract_skills_from_text("Skills: Node.js, Express, MongoDB")
    assert "Express" not in extract_skills_from_text("Please express your ideas clearly.")

    # 6. Sending empty {} to PUT /api/profile must be rejected (400) and never wipe profile
    db_file = tmp_path / "wipe.db"
    monkeypatch.setattr(config, "DB_PATH", db_file)
    monkeypatch.setattr("app.db.DB_PATH", db_file)
    init_db(db_file)
    with TestClient(main.app) as client:
        r = client.put("/api/profile", json={})
        assert r.status_code == 400
        # Manual job defaults to status "new" (not auto "saved")
        r = client.post("/api/jobs/manual", json={"title": "QA Intern", "company": "Demo", "location": "India"})
        assert r.status_code == 200
        assert r.json()["status"] == "new"


def test_part_a_audit_regressions(tmp_path: Path, monkeypatch):
    from app.fresher_meta import extract_fresher_meta
    from app.profile import save_profile

    # 1. Partial profile payload {"identity":{"full_name":"X"}} must be rejected (400)
    db_file = tmp_path / "parta.db"
    monkeypatch.setattr(config, "DB_PATH", db_file)
    monkeypatch.setattr("app.db.DB_PATH", db_file)
    init_db(db_file)
    with TestClient(main.app) as client:
        r = client.put("/api/profile", json={"identity": {"full_name": "X"}})
        assert r.status_code == 400

    # Timestamped backups written to data/backups/ (never overwriting a single .bak)
    prof_path = tmp_path / "profile.yaml"
    monkeypatch.setattr("app.profile.PROFILE_PATH", prof_path)
    save_profile(_fixture_profile())
    save_profile(_fixture_profile())
    save_profile(_fixture_profile())
    backups = list((tmp_path / "backups").glob("profile_*.yaml.bak"))
    assert len(backups) == 2

    # 2. "Pay Rs 2000 as training charges." -> scam flag, NOT shown as pay
    m_train = extract_fresher_meta("Intern", "Pay Rs 2000 as training charges.")
    assert any(f["flag"] == "Pay for training" for f in m_train["scam_flags"])
    assert m_train["compensation"] == ""

    # 3. "Bond: 18 months." -> detected as service bond
    m_bond = extract_fresher_meta("Developer", "Bond: 18 months.")
    assert "18 months" in m_bond["service_bond"].lower()

    # 4. "Minimum 65 percent in B.Tech" -> detected as marks cutoff
    m_pct = extract_fresher_meta("Graduate", "Minimum 65 percent in B.Tech")
    assert m_pct["cgpa_cutoff"] == "65%+"

    # 5. "Minimum two years' experience." -> fails 1-year fresher limit
    res_two = evaluate_eligibility(
        {"title": "Python Developer", "location": "Hyderabad, India", "description": "Minimum two years' experience."},
        _prefs(),
    )
    assert res_two["years_required"] == 2
    assert res_two["is_eligible"] is False


def test_eight_fixes_regressions():
    from app.eligibility import TAG_INSTITUTE_LOCKED, compute_verdict
    from app.ollama_client import verify_summary_facts
    from app.sources.base import query_matches_text

    # 1. "early-stage ... each stage" must NOT be flagged as French; real French/German/Spanish stay blocked
    en_stage = evaluate_eligibility(
        {
            "title": "MLOps Engineer (Fresher)",
            "location": "KA, India",
            "description": "Join our early-stage AI startup and own ML workflows at each stage of deployment.",
        },
        _prefs(),
    )
    assert en_stage["is_eligible"] is True

    for lang_title, lang_desc in [
        ("Développeur Python (H/F)", "Nous recherchons un développeur pour rejoindre notre équipe."),
        ("Softwareentwickler (m/w/d)", "Wir suchen einen Entwickler. Deine Aufgaben: Python, Docker."),
        ("Desarrollador Python", "Buscamos un desarrollador con experiencia en requisitos de backend."),
    ]:
        blocked = evaluate_eligibility(
            {"title": lang_title, "location": "Remote", "description": lang_desc, "remote_flag": True},
            _prefs(),
        )
        assert blocked["is_eligible"] is False

    # 2. "up to two years" / "fresher or up to 2 years" passes 1-year limit
    up_to = evaluate_eligibility(
        {
            "title": "Fresher AI Developer",
            "location": "Remote, India",
            "description": "You can be a fresher, or have up to two years of experience.",
            "remote_flag": True,
        },
        _prefs(),
    )
    assert up_to["is_eligible"] is True
    assert up_to["years_required"] == 0

    # 3. "IIT Bombay Only" blocked unless user's college matches
    iit_blocked = evaluate_eligibility(
        {
            "title": "AI & Full Stack Developer",
            "location": "Mumbai, India",
            "description": "Institute: IIT Bombay Only. Experience: Fresher / 0-2 years.",
        },
        {**_prefs(), "institution": "Pace Institute of Technology and Sciences"},
    )
    assert iit_blocked["eligibility_tag"] == TAG_INSTITUTE_LOCKED
    assert iit_blocked["is_eligible"] is False

    iit_allowed = evaluate_eligibility(
        {
            "title": "AI & Full Stack Developer",
            "location": "Mumbai, India",
            "description": "Institute: IIT Bombay Only.",
        },
        {**_prefs(), "institution": "IIT Bombay"},
    )
    assert iit_allowed["is_eligible"] is True

    # 4. Scam flags force Blocked in single backend compute_verdict with a reason
    v_scam = compute_verdict(
        {"is_eligible": True, "eligibility_tag": "india_location", "match_score": 90.0},
        scam_flags=[{"flag": "Upfront payment", "snippet": "pay Rs 2000"}],
    )
    assert v_scam["verdict"] == "blocked"
    assert "Upfront payment" in v_scam["verdict_reason"]

    # 5. Search matches query words separately and ignores "fresher" as required literal text
    assert query_matches_text("python fresher", "Backend Engineer — Python & FastAPI") is True
    assert query_matches_text("python react fresher", "Backend Engineer — Python & FastAPI") is False

    # 7. Site Supervisor, Patent Analyst, Hardware developer, Electronics Design blocked
    for title in ["Site Supervisor", "Patent Analyst Intern", "Hardware developer intern", "Electronics Design Intern"]:
        res = evaluate_eligibility({"title": title, "location": "India", "description": "Freshers welcome"}, _prefs())
        assert res["is_eligible"] is False, f"Expected blocked for: {title}"

    # 8. Ollama fact guard rejects unsupported "including desktop support tasks"
    prof = _fixture_profile()
    ok, reason = verify_summary_facts(
        "Interned in security testing, including desktop support tasks.",
        prof,
    )
    assert ok is False
    assert "desktop support" in reason.lower()


def test_final_six_audit_fixes():
    from app.eligibility import (
        TAG_CLEARANCE_LOCKED,
        TAG_DEGREE_LOCKED,
        TAG_LANGUAGE_MISMATCH,
        TAG_OFF_TARGET,
        TAG_REGION_LOCKED,
        TAG_VISA_SPONSORSHIP,
        compute_verdict,
    )
    from app.main import TailorDraftRequest, TailorRequest
    from app.sources.ats import DEFAULT_ASHBY_BOARDS, DEFAULT_GREENHOUSE_BOARDS, DEFAULT_LEVER_BOARDS

    # 1. Mixed "5+ Years of Experience (Fresher Can Also Apply)" -> verdict Check (not Apply)
    mixed_job = {
        "title": "AI/ML Developer",
        "location": "JH, India",
        "description": "5+ Years of Experience (Fresher Can Also Apply). Python and ML.",
        "is_eligible": True,
        "eligibility_tag": "india_location",
        "match_score": 57.0,
    }
    v_mixed = compute_verdict(mixed_job)
    assert v_mixed["verdict"] == "check"
    assert "fresher" in v_mixed["verdict_reason"].lower()

    # 2. Block US-only remote, Poly clearance, Marketing Intern, and Burmese Language Project Contributor
    r_us = evaluate_eligibility({"title": "Research Engineer", "location": "Remote (US)", "description": "Python", "remote_flag": True}, _prefs())
    assert r_us["eligibility_tag"] == TAG_REGION_LOCKED
    assert r_us["is_eligible"] is False

    r_poly = evaluate_eligibility({"title": "Deployment Strategist", "location": "Washington, D.C.", "description": "Active Full Scope Poly Level clearance required."}, _prefs())
    assert r_poly["eligibility_tag"] == TAG_CLEARANCE_LOCKED
    assert r_poly["is_eligible"] is False

    r_mkt = evaluate_eligibility({"title": "Marketing Intern", "location": "India", "description": "Social media."}, _prefs())
    assert r_mkt["eligibility_tag"] == TAG_OFF_TARGET
    assert r_mkt["is_eligible"] is False

    r_bur = evaluate_eligibility({"title": "Burmese Language Project Contributor", "location": "Myanmar", "description": "Translation."}, _prefs())
    assert r_bur["eligibility_tag"] in (TAG_LANGUAGE_MISMATCH, TAG_REGION_LOCKED)
    assert r_bur["is_eligible"] is False

    # 3. Require Master's = Blocked; "Extensive experience" with no years = Check
    r_ms = evaluate_eligibility({"title": "Data Scientist", "location": "HR, India", "description": "Academic Qualification: Master's from a top institute."}, _prefs())
    assert r_ms["eligibility_tag"] == TAG_DEGREE_LOCKED
    assert r_ms["is_eligible"] is False

    v_ext = compute_verdict({
        "title": "Alliances Field Engineer",
        "location": "Home based - Worldwide",
        "description": "Extensive experience with Linux and Kubernetes.",
        "is_eligible": True,
        "eligibility_tag": "worldwide_remote",
        "years_required": None,
        "match_score": 61.0,
    })
    assert v_ext["verdict"] == "check"
    assert "extensive experience" in v_ext["verdict_reason"].lower()

    # 4. Visa sponsorship returns explicit sentence as evidence
    r_visa = evaluate_eligibility(
        {"title": "Backend Engineer", "location": "London", "description": "We provide full visa sponsorship for international engineers."},
        _prefs(),
    )
    assert r_visa["eligibility_tag"] == TAG_VISA_SPONSORSHIP
    assert "visa sponsorship" in r_visa["eligibility_reason"].lower()

    # 5. Ollama summaries opt-in only (False by default)
    assert TailorDraftRequest().use_ollama is False
    assert TailorRequest().use_ollama is False

    # 6. Confirmed 404 ATS boards removed
    for dead_gh in ("automattic", "postman", "browserstack", "razorpay", "atlassian", "grafana", "hashicorp"):
        assert dead_gh not in DEFAULT_GREENHOUSE_BOARDS
    for dead_lv in ("netflix", "slice", "drata", "linear"):
        assert dead_lv not in DEFAULT_LEVER_BOARDS
    assert "retool" not in DEFAULT_ASHBY_BOARDS


def test_studio_summary_reasons_html_and_sparse_score():
    import asyncio
    from app.ollama_client import generate_tailored_summary, verify_summary_facts
    from app.resume_pdf import build_tailoring_draft
    from app.sources.base import strip_html

    prof = _fixture_profile()

    # 1. Summary must reject implying work at target company
    ok, reason = verify_summary_facts("Built APIs during my time at AcmeCorp.", prof, company="AcmeCorp")
    assert ok is False
    assert "acmecorp" in reason.lower()

    # Deterministic summary mentions ONLY selected experience/projects for that PDF
    s_no_exp, used_ai = asyncio.run(
        generate_tailored_summary(
            {"title": "QA Intern", "company": "AcmeCorp", "matched_skills": ["Playwright"]},
            prof,
            use_ollama=False,
            selected_experience=[],
            selected_projects=prof["projects"],
        )
    )
    assert used_ai is False
    assert "DemoCorp" not in s_no_exp
    assert "Test Suite" in s_no_exp

    # 2. Tailoring draft returns explicit selection reasons
    draft = build_tailoring_draft(
        {"title": "QA Intern", "description": "Playwright TypeScript Pytest", "matched_skills": ["Playwright", "TypeScript"]},
        prof,
        track_id="qa",
    )
    assert 0 in draft["experience_reasons"] and draft["experience_reasons"][0]
    assert 0 in draft["project_reasons"] and "Playwright" in draft["project_reasons"][0]

    # 3. HTML stripping preserves line breaks & bullets with zero raw HTML
    cleaned = strip_html("<h2>Role</h2><p>First line.<br>Second line.</p><ul><li>Bullet A</li><li>Bullet B</li></ul><script>alert(1)</script>")
    assert "<" not in cleaned and ">" not in cleaned
    assert "\n" in cleaned
    assert "• Bullet A" in cleaned
    assert "• Bullet B" in cleaned

    # 4. Sparse 4-skill JD stays well below 100%
    m_sparse = match_job_to_profile(
        {"title": "Python Developer", "description": "Python, TypeScript, JavaScript, SQL."},
        prof,
    )
    assert len(m_sparse["matched_skills"]) == 4
    assert m_sparse["match_score"] < 100.0


def test_six_polish_fixes():
    from app.eligibility import classify_seniority
    from app.main import ManualJobRequest
    from app.ollama_client import verify_summary_facts
    from app.resume_pdf import build_tailoring_draft
    from app.sources.base import strip_html

    # 1. verify_summary_facts rejects ANY mention of target company (with or without "Inc.", case-insensitive)
    prof_with_internship = _fixture_profile()
    assert prof_with_internship["experience"]  # ensure profile has an internship
    for summary in [
        "Seeking a role at Acme Corp Inc.",
        "Excited to join acme corp as a QA engineer.",
        "Targeting ACME CORP for automation work.",
    ]:
        ok, reason = verify_summary_facts(summary, prof_with_internship, company="Acme Corp Inc.")
        assert ok is False, f"Should reject mentioning target company: {summary}"
        assert "company" in reason.lower()

    # 2. ManualJobRequest defaults remote_flag to False
    req = ManualJobRequest(title="QA Intern", company="Demo")
    assert req.remote_flag is False

    # 3. Seniority derives from required years (never "fresher (8+ yrs)")
    sen, yrs = classify_seniority("Junior QA Intern", "Requires 8+ years of experience in automation.")
    assert sen == "senior"
    assert yrs == 8
    sen_mid, yrs_mid = classify_seniority("Associate Developer", "Experience: 4 years.")
    assert sen_mid == "mid"
    assert yrs_mid == 4

    # 5. strip_html drops <script> and <style> contents completely & removes blank lines between bullets
    cleaned = strip_html(
        "<style>body{color:red}</style>"
        "<p>Overview</p>"
        "<ul><li>Item 1</li>\n\n<li>Item 2</li></ul>"
        "<script>window.evil='BAD_TOKEN'</script>"
    )
    assert "color:red" not in cleaned
    assert "BAD_TOKEN" not in cleaned
    assert "• Item 1\n• Item 2" in cleaned

    # 6. Stop-words excluded from "JD keywords" in Resume Studio reasons
    draft = build_tailoring_draft(
        {
            "title": "Real Work With Time",
            "description": "real time work with and for the team",
            "matched_skills": ["Playwright"],
        },
        prof_with_internship,
        track_id="qa",
    )
    all_reasons = " ".join(draft["project_reasons"].values()) + " " + " ".join(draft["experience_reasons"].values())
    for sw in ("with", "real", "for", "and", "the"):
        assert f"JD keywords: {sw}" not in all_reasons


def test_step2_resume_content_rules():
    import asyncio
    import re
    from app.ollama_client import generate_tailored_summary
    from app.resume_pdf import build_default_skill_lines, choose_track_for_job, select_best_bullets

    prof = _fixture_profile()
    prof["core_skills"] = ["Python", "SQL", "Git"]
    prof["never_on_resumes"] = ["PHP", "Computer Vision"]
    prof["skills"]["confirmed_extra"] = ["PHP", "Computer Vision"]
    prof["projects"] = [
        {
            "name": "Multi-Theme App",
            "tech": ["Python", "Playwright", "FastAPI", "PostgreSQL"],
            "tracks": ["qa", "backend"],
            "bullets": [
                {"text": "Built automated Playwright tests cutting regression time by 50%.", "themes": ["testing"]},
                {"text": "Implemented REST API endpoints with FastAPI and PostgreSQL.", "themes": ["backend", "data"]},
                {"text": "Added SSRF protections and security headers for tenant isolation.", "themes": ["security"]},
            ],
        }
    ]

    # 1. Track chosen from job title + JD (not fixed default)
    assert choose_track_for_job({"title": "Backend API Engineer", "description": "FastAPI PostgreSQL REST API"}, prof) == "backend"
    assert choose_track_for_job({"title": "QA Automation Engineer", "description": "Playwright Pytest regression testing"}, prof) == "qa"

    # 2. Skills: Core skills first, ONLY JD or Core, max 4 lines, NO "Additional Skills", never_on_resumes excluded
    lines = build_default_skill_lines(
        prof,
        matched_skills=["FastAPI", "PHP", "Computer Vision"],
        track=prof["role_tracks"][1],
        extra_skills=["PHP", "Computer Vision"],
    )
    assert 1 <= len(lines) <= 4
    assert lines[0]["label"] == "Core Skills"
    assert all(line["label"] != "Additional Skills" for line in lines)
    joined = " ".join(line["items"] for line in lines)
    assert "PHP" not in joined
    assert "Computer Vision" not in joined
    assert "FastAPI" in joined

    # 3. Best 2 themed bullets picked by JD
    qa_bullets = select_best_bullets(prof["projects"][0], {"title": "QA Automation", "description": "Playwright testing security"}, limit=2)
    assert len(qa_bullets) == 2
    assert any("Playwright" in b for b in qa_bullets)

    # 4. Summary: NO degree, NO CGPA, NO filler; includes one concrete numeric fact + target role, NO target company
    s, used_ai = asyncio.run(
        generate_tailored_summary(
            {"title": "Backend Engineer", "company": "SecretTargetCorp", "matched_skills": ["FastAPI", "PostgreSQL"]},
            prof,
            headline="Backend Engineer",
            use_ollama=False,
            selected_experience=prof["experience"],
            selected_projects=prof["projects"],
        )
    )
    assert used_ai is False
    assert "SecretTargetCorp" not in s
    assert "B.Tech CS" not in s
    assert "cgpa" not in s.lower()
    assert "DemoCorp" in s
    assert "Backend Engineer" in s
    assert re.search(r"\d+", s)


def test_theme_switch_and_persistence_markup():
    html = (Path(__file__).resolve().parent.parent / "static" / "index.html").read_text("utf-8")
    css = (Path(__file__).resolve().parent.parent / "static" / "styles.css").read_text("utf-8")
    js = (Path(__file__).resolve().parent.parent / "static" / "app.js").read_text("utf-8")

    # Light & dark theme buttons and localStorage bootstrap present
    assert 'data-theme="light"' in html
    assert 'data-set-theme="light"' in html
    assert 'data-set-theme="dark"' in html
    assert "gethired_theme" in html
    assert "gethired_theme" in js
    assert "applyTheme" in js

    # Both theme token blocks defined in CSS
    assert '[data-theme="light"]' in css
    assert '[data-theme="dark"]' in css

    # Exact v2 labels present
    for label in ("Applications", "Skills to learn", "Fetch new", "Where:", "+ Filter locations", "Tailor resume", "Why you can apply", "Projects to show for this job", "Full job description"):
        assert label in html or label in js, f"Missing design v2 label: {label}"


def test_steps_1_3_4_prefill_removed_studio_preview_and_jd():
    readme = (Path(__file__).resolve().parent.parent / "README.md").read_text("utf-8")
    html = (Path(__file__).resolve().parent.parent / "static" / "index.html").read_text("utf-8")
    js = (Path(__file__).resolve().parent.parent / "static" / "app.js").read_text("utf-8")

    # Step 1: pre-fill removed completely
    assert not (Path(__file__).resolve().parent.parent / "app" / "prefill.py").exists()
    assert "Browser extension for auto-fill is planned." in readme
    assert "playwright" not in readme.lower()
    assert "btn-prefill-apply" not in html
    assert "triggerPrefill" not in js

    # Step 3 & 4: full-page Resume Studio + Add project/cert + structured safe JD
    assert 'id="tab-studio"' in html
    assert 'id="studio-pdf-frame"' in html
    assert "+ Add project" in html
    assert "+ Add certification" in html
    assert "renderStructuredJD" in js


def test_item1_query_expansion_per_role_track():
    from app.sources.query_expansion import ENTRY_SYNONYMS, expand_queries_by_track

    prof = _fixture_profile()
    res = expand_queries_by_track("python fresher", prof, max_queries=15)
    assert res["base_query"] == "python fresher"
    assert res["synonyms"] == ["trainee", "GET", "associate", "apprentice", "junior"]
    assert res["queries"][0] == "python fresher"
    joined = " | ".join(res["queries"]).lower()
    for syn in ENTRY_SYNONYMS:
        assert syn.lower() in joined
    assert "qa" in res["by_track"]
    assert "backend" in res["by_track"]
    assert len(res["by_track"]["qa"]["queries"]) == 5

    # API preview endpoint works cleanly
    with TestClient(main.app) as client:
        r = client.get("/api/fetch/expand?query=python")
        assert r.status_code == 200
        data = r.json()
        assert data["queries"]
        assert "trainee" in " ".join(data["queries"]).lower()


def test_item2_fresher_checklist_with_profile_comparison():
    from app.fresher_meta import build_fresher_checklist
    from app.sources.query_expansion import expand_queries_by_track

    # Verify hyphenated track name stays intact ("Full-Stack" not "Full")
    exp = expand_queries_by_track("python", {"role_tracks": [{"id": "fs", "name": "Full-Stack Developer"}]})
    assert any("Full-Stack trainee" in q for q in exp["queries"])

    prof = {
        "education": [{"degree": "B.Tech AI & DS", "dates": "2022–2026", "score": "CGPA: 8.2/10.0"}]
    }
    desc = (
        "Eligible for 2026 batch graduates only. "
        "Minimum 7.5 CGPA required in graduation. "
        "Candidates must sign a 2 year service bond. "
        "Stipend: Rs 15,000 per month during internship."
    )
    rows = {r["key"]: r for r in build_fresher_checklist("Software Trainee", desc, profile=prof)}
    assert rows["batch_year"]["status"] == "pass"
    assert "2026" in rows["batch_year"]["evidence"]
    assert rows["cgpa_cutoff"]["status"] == "pass"
    assert "7.5" in rows["cgpa_cutoff"]["evidence"]
    assert rows["bond"]["status"] == "warn"
    assert "bond" in rows["bond"]["evidence"].lower()
    assert rows["stipend"]["status"] == "pass"
    assert "15,000" in rows["stipend"]["evidence"]

    # Failing batch & CGPA
    bad_desc = "Open for 2024 batch only. Minimum 9.0 CGPA mandatory."
    bad_rows = {r["key"]: r for r in build_fresher_checklist("Trainee", bad_desc, profile=prof)}
    assert bad_rows["batch_year"]["status"] == "fail"
    assert bad_rows["cgpa_cutoff"]["status"] == "fail"


def test_item3_posting_age_sort_and_stale_filter(tmp_path: Path, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app.db import get_conn, upsert_job
    from app.main import _compute_age_info

    now = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
    fresh = _compute_age_info((now - timedelta(days=2)).isoformat(), now=now)
    stale = _compute_age_info((now - timedelta(days=45)).isoformat(), now=now)
    assert fresh["age_days"] == 2 and fresh["age_label"] == "2d ago" and fresh["is_stale"] is False
    assert stale["age_days"] == 45 and stale["is_stale"] is True

    db_file = tmp_path / "age.db"
    monkeypatch.setattr(config, "DB_PATH", db_file)
    monkeypatch.setattr("app.db.DB_PATH", db_file)
    init_db(db_file)
    with get_conn(db_file) as conn:
        for idx, days_ago in [(1, 45), (2, 1), (3, 10)]:
            posted = (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()
            upsert_job(conn, {
                "external_id": f"age_{idx}",
                "source": "manual",
                "title": f"Job {idx}",
                "company": "TestCo",
                "location": "Bengaluru, India",
                "description": "Python fresher",
                "posted_at": posted,
                "eligibility_tag": TAG_INDIA_LOCATION,
                "is_eligible": True,
                "match_score": 80.0,
            })

    with TestClient(main.app) as client:
        r_all = client.get("/api/jobs?sort=newest")
        assert r_all.status_code == 200
        ids = [j["external_id"] for j in r_all.json()["jobs"]]
        assert ids == ["age_2", "age_3", "age_1"]

        r_filtered = client.get("/api/jobs?sort=newest&hide_older_than_days=30")
        assert r_filtered.status_code == 200
        body = r_filtered.json()
        assert [j["external_id"] for j in body["jobs"]] == ["age_2", "age_3"]
        assert body["hidden_stale"] == 1


def test_item4_verdict_feedback_accuracy_log(tmp_path: Path, monkeypatch):
    from app.db import get_conn, upsert_job

    db_file = tmp_path / "fb.db"
    fb_file = tmp_path / "verdict_feedback.jsonl"
    monkeypatch.setattr(config, "DB_PATH", db_file)
    monkeypatch.setattr("app.db.DB_PATH", db_file)
    monkeypatch.setattr(main, "VERDICT_FEEDBACK_PATH", fb_file)
    init_db(db_file)
    with get_conn(db_file) as conn:
        jid, _ = upsert_job(conn, {
            "external_id": "fb_1",
            "source": "manual",
            "title": "QA Trainee",
            "company": "Acme",
            "location": "Hyderabad, India",
            "description": "Playwright fresher",
            "eligibility_tag": TAG_INDIA_LOCATION,
            "is_eligible": True,
            "match_score": 85.0,
        })

    with TestClient(main.app) as client:
        r1 = client.post(
            f"/api/jobs/{jid}/verdict-feedback",
            json={"verdict": "apply", "is_correct": True},
        )
        assert r1.status_code == 200
        assert r1.json()["total_labels"] == 1

        r2 = client.post(
            f"/api/jobs/{jid}/verdict-feedback",
            json={"verdict": "check", "is_correct": False, "expected_verdict": "apply", "note": "clearly fresher"},
        )
        assert r2.status_code == 200
        assert r2.json()["total_labels"] == 2

        summary = client.get("/api/verdict-feedback").json()
        assert summary["total"] == 2
        assert summary["correct"] == 1
        assert summary["incorrect"] == 1
        assert summary["accuracy_pct"] == 50.0


def test_item5_extra_scam_signals_with_sentences():
    from app.fresher_meta import extract_fresher_meta

    # 1. Laptop/processing fee + sentence
    r1 = extract_fresher_meta("QA Intern", "Selected candidates must pay a laptop deposit of Rs 3000 before joining.")
    assert any(f["flag"] == "Security deposit" and "laptop deposit" in f["sentence"].lower() for f in r1["scam_flags"])

    # 2. Free-mail contact + WhatsApp contact
    r2 = extract_fresher_meta("Data Entry Trainee", "Send your resume to hiringteam2026@gmail.com. Apply via WhatsApp to apply quickly.")
    flags2 = {f["flag"]: f["sentence"] for f in r2["scam_flags"]}
    assert "Free-mail contact" in flags2 and "gmail.com" in flags2["Free-mail contact"]
    assert "WhatsApp/Telegram-only" in flags2 and "whatsapp" in flags2["WhatsApp/Telegram-only"].lower()

    # 3. Missing company site
    r3 = extract_fresher_meta("Support Associate", "We are a stealth startup and currently have no official website.")
    assert any(f["flag"] == "Missing company site" and "no official website" in f["sentence"].lower() for f in r3["scam_flags"])

    # 4. Unrealistic fresher pay
    r4 = extract_fresher_meta("Work from home Fresher", "Earn up to Rs 5000 per day with zero skills.")
    assert any(f["flag"] == "Unrealistic pay" and "5000 per day" in f["sentence"].lower() for f in r4["scam_flags"])

    # 5. Legit company posting with realistic fresher pay should NOT trigger scam flags
    r5 = extract_fresher_meta("Software Trainee", "Stipend Rs 15,000 per month. Send inquiries to careers@acme.in. We do not charge any fee.")
    assert r5["scam_flags"] == []


def test_six_refinements_verdicts_location_rescore_clean_expand_timing(tmp_path: Path, monkeypatch):
    import time
    from app.eligibility import compute_verdict
    from app.fresher_meta import build_fresher_checklist, extract_fresher_meta
    from app.sources.query_expansion import expand_queries_by_track

    # 1. Free-mail or WhatsApp alone => Check (not Blocked); fee OR 2+ strong flags => Blocked
    base_job = {"is_eligible": True, "eligibility_tag": "india_location", "match_score": 80.0}
    v_gmail = compute_verdict(base_job, [{"flag": "Free-mail contact", "sentence": "send to hr@gmail.com"}])
    assert v_gmail["verdict"] == "check"
    assert "Free-mail contact" in v_gmail["verdict_reason"]

    v_wa = compute_verdict(base_job, [{"flag": "WhatsApp/Telegram-only", "sentence": "whatsapp only"}])
    assert v_wa["verdict"] == "check"
    assert "WhatsApp/Telegram-only" in v_wa["verdict_reason"]

    v_fee = compute_verdict(base_job, [{"flag": "Registration fee", "sentence": "registration fee Rs 500"}])
    assert v_fee["verdict"] == "blocked"
    assert "Registration fee" in v_fee["verdict_reason"]

    v_two = compute_verdict(base_job, [
        {"flag": "Free-mail contact", "sentence": "hr@gmail.com"},
        {"flag": "WhatsApp/Telegram-only", "sentence": "whatsapp only"},
    ])
    assert v_two["verdict"] == "blocked"
    assert "Free-mail contact" in v_two["verdict_reason"]

    # 2. UI has searchable multi-select location picker + strict chip filtering
    html = (Path(__file__).resolve().parent.parent / "static" / "index.html").read_text("utf-8")
    js = (Path(__file__).resolve().parent.parent / "static" / "app.js").read_text("utf-8")
    assert 'id="location-picker"' in html
    assert 'id="loc-search"' in html
    assert "renderLocationPicker" in js
    assert "Clear location filter" in js

    # 4. Leading "* " stripped from bond, pay, and evidence text
    desc = "* Bond: 18 months.\n* Stipend: Rs 12,000 per month.\n* Send inquiries to hr@gmail.com."
    fm = extract_fresher_meta("Trainee", desc)
    assert not fm["service_bond"].startswith("*")
    assert not fm["compensation"].startswith("*")
    checklist = build_fresher_checklist("Trainee", desc, profile={"education": [{"dates": "2022-2026", "score": "8.2"}]})
    for row in checklist:
        assert not row["evidence"].startswith("*"), f"Leading * in {row}"
    for flag in fm["scam_flags"]:
        assert not flag["sentence"].startswith("*")

    # 5. Query expansion keeps own keyword first, caps at 4, drops odd mixes like "Data GET"
    prof_tracks = {
        "role_tracks": [
            {"id": "data", "name": "Data / AI / Analytics"},
            {"id": "cyber", "name": "Cybersecurity"},
            {"id": "qa", "name": "QA Automation"},
        ]
    }
    exp = expand_queries_by_track("python fresher", prof_tracks, max_queries=4)
    assert exp["queries"][0] == "python fresher"
    assert len(exp["queries"]) <= 4
    assert all("Data GET" not in q for q in exp["by_track"]["data"]["queries"])
    assert all("Cybersecurity GET" not in q for q in exp["by_track"]["cyber"]["queries"])
    assert any("QA GET" == q for q in exp["by_track"]["qa"]["queries"])

    # 3 & 6. Profile save returns fast with background rescore + timing headers on /api/jobs, /api/stats, PUT /api/profile
    db_file = tmp_path / "timing.db"
    prof_file = tmp_path / "profile.yaml"
    monkeypatch.setattr(config, "DB_PATH", db_file)
    monkeypatch.setattr("app.db.DB_PATH", db_file)
    monkeypatch.setattr("app.profile.PROFILE_PATH", prof_file)
    init_db(db_file)
    with TestClient(main.app) as client:
        r_jobs = client.get("/api/jobs")
        assert r_jobs.status_code == 200
        assert "x-timing-ms" in r_jobs.headers
        assert "timing_ms" in r_jobs.json()

        r_stats = client.get("/api/stats")
        assert r_stats.status_code == 200
        assert "x-timing-ms" in r_stats.headers
        assert "timing_ms" in r_stats.json()

        p = _fixture_profile()
        r_prof = client.put("/api/profile", json=p)
        assert r_prof.status_code == 200
        assert r_prof.json()["rescoring"] is True
        assert "x-timing-ms" in r_prof.headers
        # Wait briefly for background thread to complete
        for _ in range(20):
            st = client.get("/api/rescore/status").json()
            if not st["running"]:
                break
            time.sleep(0.05)
        assert client.get("/api/rescore/status").json()["running"] is False


def test_perf_persisted_verdicts_counts_location_and_city_dedup(tmp_path: Path, monkeypatch):
    import time
    from app.db import extract_city_key, get_conn, upsert_job

    # 4. City key normalization & dedup by company + title + city
    assert extract_city_key("Bangalore, KA, India") == "bengaluru"
    assert extract_city_key("Hyderabad, TS, India") == "hyderabad"

    db_file = tmp_path / "perf.db"
    monkeypatch.setattr(config, "DB_PATH", db_file)
    monkeypatch.setattr("app.db.DB_PATH", db_file)
    init_db(db_file)
    prof = _fixture_profile()
    prof_hash = main._profile_score_hash(prof)

    with get_conn(db_file) as conn:
        j_hyd, new1 = upsert_job(conn, main._enrich_job_record({
            "external_id": "p_hyd", "source": "indeed", "title": "QA Intern",
            "company": "Acme", "location": "Hyderabad, India", "description": "Playwright fresher",
        }, prof, prof_hash))
        j_blr, new2 = upsert_job(conn, main._enrich_job_record({
            "external_id": "p_blr", "source": "indeed", "title": "QA Intern",
            "company": "Acme", "location": "Bengaluru, India", "description": "Playwright fresher",
        }, prof, prof_hash))
        # Same company + title + city (Bangalore == Bengaluru) MUST deduplicate
        j_dup, new3 = upsert_job(conn, main._enrich_job_record({
            "external_id": "p_bangalore_dup", "source": "glassdoor", "title": "QA Intern",
            "company": "Acme", "location": "Bangalore, India", "description": "Playwright fresher",
        }, prof, prof_hash))
        assert new1 is True and new2 is True and j_hyd != j_blr
        assert new3 is False and j_dup == j_blr

        # Verify persisted columns are populated in SQLite
        row = conn.execute("SELECT verdict, fresher_meta_json, scam_flags_json, fresher_checklist_json, score_hash FROM jobs WHERE id = ?", (j_hyd,)).fetchone()
        assert row["verdict"] in ("apply", "check", "blocked")
        assert row["score_hash"]

    # 2. Re-score skips unchanged jobs
    main._rescore_all_jobs(prof, force=False)
    assert main._rescore_state["skipped"] == 2

    # 3. Tab counts (Apply/Check/Blocked) respect the location filter
    with TestClient(main.app) as client:
        all_vc = client.get("/api/stats").json()["verdict_counts"]
        hyd_jobs = client.get("/api/jobs?locations=Hyderabad").json()
        hyd_stats = client.get("/api/stats?locations=Hyderabad").json()
        assert sum(all_vc.values()) == 2
        assert sum(hyd_jobs["verdict_counts"].values()) == 1
        assert hyd_stats["verdict_counts"] == hyd_jobs["verdict_counts"]

    # 1. Benchmark 1,000 persisted jobs: /api/jobs and /api/stats MUST be under 300ms
    with get_conn(db_file) as conn:
        base_rows = [
            (
                f"bench_{i}", "bench", f"Software Engineer {i}", "BenchCo",
                "Hyderabad, India" if i % 2 == 0 else "Bengaluru, India",
                "", "Python FastAPI SQL", 0, 0, "", "2026-12-20",
                "india_location", "India", "fresher", 0, 1, "backend", "Backend",
                75.0, "[]", "[]", "apply" if i % 3 == 0 else "check",
                "Apply" if i % 3 == 0 else "Check", "ok", "{}", "[]", "[]",
                f"v{main.RULES_VERSION}:bench", "new", "", "", "2026-12-20", "2026-12-20",
            )
            for i in range(1000)
        ]
        conn.executemany(
            """
            INSERT INTO jobs (
                external_id, source, title, company, location, url, description,
                remote_flag, visa_flag, salary, posted_at,
                eligibility_tag, eligibility_reason, seniority_tag, years_required,
                is_eligible, best_track_id, best_track_name, match_score,
                matched_skills, missing_skills, verdict, verdict_label,
                verdict_reason, fresher_meta_json, scam_flags_json,
                fresher_checklist_json, score_hash, status, notes, applied_at,
                updated_at, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            base_rows,
        )

    with TestClient(main.app) as client:
        t0 = time.perf_counter()
        rj = client.get("/api/jobs?limit=1000")
        ms_jobs = (time.perf_counter() - t0) * 1000.0
        t0 = time.perf_counter()
        rs = client.get("/api/stats")
        ms_stats = (time.perf_counter() - t0) * 1000.0
        assert rj.status_code == 200 and len(rj.json()["jobs"]) == 1000
        assert rs.status_code == 200 and rs.json()["total_jobs"] == 1002
        assert ms_jobs < 300.0, f"/api/jobs too slow for 1000 jobs: {ms_jobs:.2f}ms"
        assert ms_stats < 300.0, f"/api/stats too slow for 1000 jobs: {ms_stats:.2f}ms"


def test_rules_version_and_startup_auto_rescore(tmp_path: Path, monkeypatch):
    import time
    from app.db import get_conn

    db_file = tmp_path / "rv.db"
    prof_file = tmp_path / "profile.yaml"
    monkeypatch.setattr(config, "DB_PATH", db_file)
    monkeypatch.setattr("app.db.DB_PATH", db_file)
    monkeypatch.setattr("app.profile.PROFILE_PATH", prof_file)
    monkeypatch.setattr(main, "RULES_VERSION", "1")
    init_db(db_file)

    # Seed a legacy job with empty verdict and score_hash
    with get_conn(db_file) as conn:
        conn.execute(
            """
            INSERT INTO jobs (external_id, source, title, company, location, description, created_at)
            VALUES ('legacy_1', 'manual', 'QA Intern', 'Demo', 'Hyderabad, India', 'Playwright fresher', '2026-12-20')
            """
        )

    assert main._needs_startup_rescore() == 1

    # Startup automatically triggers background rescore and populates persisted columns
    with TestClient(main.app) as client:
        for _ in range(40):
            if not client.get("/api/rescore/status").json()["running"]:
                break
            time.sleep(0.05)
        st = client.get("/api/stats").json()
        lj = client.get("/api/jobs?limit=500").json()
        assert st["verdict_counts"] == lj["verdict_counts"]
        assert main._needs_startup_rescore() == 0

    with get_conn(db_file) as conn:
        h1 = conn.execute("SELECT score_hash FROM jobs WHERE external_id = 'legacy_1'").fetchone()[0]
    assert h1.startswith("v1:")

    # Bumping RULES_VERSION must force a re-score (skipped == 0)
    monkeypatch.setattr(main, "RULES_VERSION", "2")
    assert main._needs_startup_rescore() == 1
    main._rescore_all_jobs(main.load_profile(), force=False)
    assert main._rescore_state["skipped"] == 0
    with get_conn(db_file) as conn:
        h2 = conn.execute("SELECT score_hash FROM jobs WHERE external_id = 'legacy_1'").fetchone()[0]
    assert h2.startswith("v2:")
    assert h2 != h1


def test_m1_core_resume_two_pdfs_and_bond_speed(tmp_path: Path, monkeypatch):
    import asyncio
    import re
    import time
    from pypdf import PdfReader
    from app.fresher_meta import BOND_RE
    from app.ollama_client import generate_tailored_summary
    from app.resume_pdf import build_tailoring_draft, generate_tailored_pdf

    exports_dir = tmp_path / "exports"
    exports_dir.mkdir()
    monkeypatch.setattr("app.resume_pdf.EXPORTS_DIR", exports_dir)

    # 100% fake sample profile (zero personal data)
    fake_profile = {
        "identity": {
            "full_name": "Alex Rivera",
            "email": "alex.rivera@example.com",
            "phone": "+1-555-0100",
            "location": "Sample City",
            "linkedin": "https://linkedin.com/in/alex-rivera-demo",
            "github": "https://github.com/alex-rivera-demo",
        },
        "core_skills": ["Python", "SQL", "Git"],
        "never_on_resumes": ["PHP"],
        "skills": {
            "languages": ["Python", "SQL", "Bash"],
            "cloud_and_ml": ["Docker", "Kubernetes", "CI/CD", "MLflow", "PyTorch"],
            "support_and_ops": ["Linux", "TCP/IP", "Troubleshooting", "Ticketing Systems"],
        },
        "role_tracks": [
            {"id": "support", "name": "IT Support Engineer", "title_keywords": ["support", "helpdesk", "desktop"], "core_skills": ["Linux", "Troubleshooting", "TCP/IP"]},
            {"id": "mlops", "name": "MLOps Engineer", "title_keywords": ["mlops", "ml", "devops"], "core_skills": ["Docker", "Kubernetes", "MLflow"]},
        ],
        "education": [{"degree": "B.S. Computer Science", "institution": "Sample University", "year": "2026", "score": "GPA 3.8/4.0"}],
        "experience": [
            {
                "role": "IT Operations Intern",
                "company": "Northwind Demo Systems",
                "duration": "2025–2026",
                "tracks": ["support"],
                "tech": ["Linux", "TCP/IP", "Troubleshooting"],
                "bullets": [
                    "Resolved 120+ hardware and network tickets with 96% SLA compliance.",
                    "Automated workstation imaging scripts cutting setup time by 45%.",
                    "Documented 25 recurring troubleshooting runbooks for onboarding staff.",
                ],
            }
        ],
        "projects": [
            {
                "name": "ModelDeploy Pipeline",
                "link": "https://github.com/alex-rivera-demo/modeldeploy",
                "tracks": ["mlops"],
                "tech": ["Python", "Docker", "Kubernetes", "MLflow"],
                "bullets": [
                    {"text": "Containerized inference APIs serving 1,200 req/min on Kubernetes.", "themes": ["backend", "data"]},
                    {"text": "Tracked 40+ training experiments with MLflow and automated CI/CD deploys.", "themes": ["data", "testing"]},
                    {"text": "Reduced model rollout latency by 60% using canary deployments.", "themes": ["backend"]},
                ],
            },
            {
                "name": "NetDiag CLI",
                "link": "https://github.com/alex-rivera-demo/netdiag",
                "tracks": ["support"],
                "tech": ["Python", "Linux", "TCP/IP"],
                "bullets": [
                    {"text": "Diagnosed DNS and packet-loss faults 3x faster across 50 test hosts.", "themes": ["support"]},
                    {"text": "Exported CSV incident summaries for shift handoffs.", "themes": ["support"]},
                    {"text": "Added exit-code alerts for automated cron health checks.", "themes": ["support"]},
                ],
            },
        ],
        "certifications": [
            {"name": "Linux Support Fundamentals", "tracks": ["support"]},
            {"name": "Cloud ML Operations Associate", "tracks": ["mlops"]},
            {"name": "Unrelated Bakery Certificate", "tracks": ["culinary"]},
        ],
    }

    jobs = [
        {
            "id": 101,
            "title": "Support Engineer (Entry-Level)",
            "company": "Contoso Demo",
            "description": "Linux troubleshooting, TCP/IP networking, ticketing systems, shift support.",
            "matched_skills": ["Linux", "TCP/IP", "Troubleshooting"],
        },
        {
            "id": 102,
            "title": "MLOps Engineer (New Grad)",
            "company": "Fabrikam Demo",
            "description": "Docker, Kubernetes, MLflow, Python CI/CD pipelines for ML serving.",
            "matched_skills": ["Docker", "Kubernetes", "MLflow", "Python"],
        },
    ]

    for job in jobs:
        draft = build_tailoring_draft(job, fake_profile)
        assert draft["skill_lines"], "Skills section must never be empty"
        assert len(draft["skill_lines"]) <= 4
        # Irrelevant certification (index 2) must be omitted
        assert 2 not in draft["selected_certifications"]

        chosen_exp = [fake_profile["experience"][i] for i in draft["selected_experience"]]
        chosen_proj = [fake_profile["projects"][i] for i in draft["selected_projects"]]
        summary, _ = asyncio.run(
            generate_tailored_summary(
                job, fake_profile, headline=draft["headline"], use_ollama=False,
                selected_experience=chosen_exp, selected_projects=chosen_proj,
            )
        )
        # Summary must have NO degree, NO GPA/CGPA, and MUST contain a concrete numeric fact
        assert "B.S." not in summary and "GPA" not in summary and "CGPA" not in summary
        assert re.search(r"\d+", summary), f"Expected concrete number in summary: {summary}"

        pdf_path = generate_tailored_pdf(
            job, fake_profile, overrides={**draft, "summary": summary}
        )
        reader = PdfReader(str(pdf_path))
        assert len(reader.pages) == 1, f"{job['title']} PDF exceeded 1 page"
        extracted = reader.pages[0].extract_text() or ""
        assert "TECHNICAL SKILLS" in extracted.upper()

    # Rewritten BOND_RE must be fast and accurate even on long non-matching text
    t0 = time.perf_counter()
    assert BOND_RE.search("Candidates must sign a 2 year service bond.")
    assert BOND_RE.search("Bond: 18 months.")
    assert BOND_RE.search("x" * 20000) is None
    assert (time.perf_counter() - t0) < 0.05


def test_bullet_rewriter_critic_and_html_templates():
    from app.bullet_rewriter import verify_bullet_rewrite
    from app.resume_html import render_resume_html

    allowed = {"Python", "Docker", "Kubernetes", "MLflow", "CI/CD", "FastAPI"}
    orig = "Built containerized APIs serving 1,200 req/min on Kubernetes."

    # Valid tightened rewrite preserving exact number & verified tools
    ok, reason = verify_bullet_rewrite(
        orig,
        "Deployed containerized Python APIs on Kubernetes serving 1,200 req/min.",
        allowed,
        company="AcmeCorp Inc.",
    )
    assert ok is True and reason == "verified"

    # Rejects invented number
    ok, reason = verify_bullet_rewrite(
        orig,
        "Deployed containerized APIs serving 1,200 req/min, cutting latency by 40%.",
        allowed,
    )
    assert ok is False and "invented number" in reason

    # Rejects dropped number
    ok, reason = verify_bullet_rewrite(
        orig,
        "Deployed high-traffic containerized APIs on Kubernetes.",
        allowed,
    )
    assert ok is False and "dropped number" in reason

    # Rejects target company name
    ok, reason = verify_bullet_rewrite(
        orig,
        "Built containerized APIs serving 1,200 req/min for AcmeCorp.",
        allowed,
        company="AcmeCorp Inc.",
    )
    assert ok is False and "company" in reason

    # Rejects unverified tool/skill
    ok, reason = verify_bullet_rewrite(
        orig,
        "Built containerized APIs serving 1,200 req/min on Kubernetes using Terraform.",
        allowed,
    )
    assert ok is False and "terraform" in reason.lower()

    # Both HTML templates render safely with zero raw script injection
    for tpl in ("modern", "minimal"):
        html_out = render_resume_html(
            identity={"full_name": "Alex <script>Rivera</script>", "email": "alex@example.com"},
            headline="MLOps Engineer",
            summary_text="Built inference APIs serving 1,200 req/min.",
            skill_lines=[{"label": "Core Skills", "items": "Python, Docker, Kubernetes"}],
            chosen_exp=[],
            chosen_proj=[],
            education=[{"degree": "B.S. CS", "institution": "Sample Univ", "year": "2026"}],
            chosen_certs=[],
            never_set=set(),
            template=tpl,
        )
        assert "<script>" not in html_out
        assert "TECHNICAL SKILLS" in html_out.upper()


def test_dynamic_skill_categories_and_github_import_helpers():
    from app.github_import import _repo_to_project_draft, parse_github_target
    from app.profile import _normalize_profile

    # 1. User-defined categories (e.g., Sales / Design) preserved with NO hardcoded empty default headings injected
    prof = _normalize_profile({
        "identity": {"full_name": "Jordan Demo"},
        "skills": {"Sales & CRM": ["Salesforce", "HubSpot"], "Analytics": ["Excel"]},
    })
    assert list(prof["skills"].keys()) == ["Sales & CRM", "Analytics"]
    for unwanted in ("frameworks", "databases_and_tools", "data_and_ai", "fundamentals"):
        assert unwanted not in prof["skills"]

    # 2. GitHub URL / username parsing
    assert parse_github_target("octocat") == ("octocat", "")
    assert parse_github_target("https://github.com/octocat") == ("octocat", "")
    assert parse_github_target("https://github.com/octocat/hello-world.git") == ("octocat", "hello-world")
    assert parse_github_target("https://example.com/not-github") == ("", "")

    # 3. Repo metadata + README -> clean review draft (no invented numbers)
    draft = _repo_to_project_draft(
        {
            "name": "ticket-triage-cli",
            "description": "CLI tool that categorizes support tickets automatically",
            "html_url": "https://github.com/demo/ticket-triage-cli",
            "language": "Python",
            "topics": ["cli", "helpdesk-automation"],
        },
        readme_text="# Ticket Triage\n\nRuns locally with SQLite storage and zero external APIs.\n",
    )
    assert draft["name"] == "ticket-triage-cli"
    assert "Python" in draft["tech"] and "Cli" in draft["tech"]
    assert len(draft["bullets"]) == 2
    assert "SQLite" in draft["bullets"][1]

    # 4. UI controls present
    html = (Path(__file__).resolve().parent.parent / "static" / "index.html").read_text("utf-8")
    js = (Path(__file__).resolve().parent.parent / "static" / "app.js").read_text("utf-8")
    assert 'id="btn-add-skill-cat"' in html
    assert 'id="btn-pf-import-github"' in html
    assert 'id="pf-projects-grid"' in html
    assert "applySelectedGithubProjects" in js
    assert "moveSkillCat" in js


def test_api_end_to_end(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test.db"
    exports_dir = tmp_path / "exports"
    exports_dir.mkdir()
    monkeypatch.setattr(config, "DB_PATH", db_file)
    monkeypatch.setattr("app.db.DB_PATH", db_file)
    monkeypatch.setattr("app.resume_pdf.EXPORTS_DIR", exports_dir)
    init_db(db_file)

    with TestClient(main.app) as client:
        # Health
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        # Add manual job
        r = client.post(
            "/api/jobs/manual",
            json={
                "title": "Python Backend Intern",
                "company": "TestLabs",
                "location": "Remote - India",
                "url": "https://example.com/job/1",
                "description": "FastAPI, Python, SQL, Redis, Docker, Kubernetes. Freshers can apply.",
                "remote_flag": True,
                "visa_flag": False,
            },
        )
        assert r.status_code == 200
        job = r.json()
        assert job["is_eligible"] is True
        assert job["eligibility_tag"] == TAG_INDIA_REMOTE
        job_id = job["id"]

        # List eligible
        r = client.get("/api/jobs?eligible_only=true")
        assert r.status_code == 200
        assert len(r.json()["jobs"]) == 1

        # Skill gaps
        r = client.get("/api/skill-gaps?eligible_only=true")
        assert r.status_code == 200
        gap_names = [g["skill"] for g in r.json()["skill_gaps"]]
        assert "Kubernetes" in gap_names
        assert "Redis" in gap_names

        # Tailor PDF + cover note (deterministic) with user-confirmed extra skills (without mutating real profile)
        r = client.post(
            f"/api/jobs/{job_id}/tailor",
            json={
                "track_id": "qa",
                "use_ollama": False,
                "extra_skills": ["Redis", "Pivot Tables"],
                "persist_extra_skills": False,
            },
        )
        assert r.status_code == 200
        tailor = r.json()
        assert tailor["used_ollama"] is False
        assert "TestLabs" in tailor["cover_note"]
        assert "Redis" in tailor["extra_skills_added"]
        assert "Pivot Tables" in tailor["cover_note"]

        # Download generated PDF
        r = client.get(tailor["download_url"])
        assert r.status_code == 200
        assert r.content.startswith(b"%PDF")

        # Update status to applied
        r = client.patch(f"/api/jobs/{job_id}", json={"status": "applied", "notes": "Submitted!"})
        assert r.status_code == 200
        assert r.json()["status"] == "applied"
        assert r.json()["applied_at"]

        # Delete job
        r = client.delete(f"/api/jobs/{job_id}")
        assert r.status_code == 200
        assert r.json()["deleted"] is True
