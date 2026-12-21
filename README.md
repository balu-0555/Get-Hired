# Get-Hired

Local-first, privacy-friendly job search, eligibility filtering, skill-gap analysis, and fact-guarded resume tailoring—built for **freshers and experienced developers** targeting **India**, **Worldwide Remote**, and **Visa Sponsorship** roles across **multiple role tracks**.

## Key Features
- **Zero-Bloat Stack:** Single Python (`FastAPI` + `SQLite` + Vanilla JS) app — no Docker, Postgres, or paid API keys required.
- **Smart Eligibility & Dealbreaker Gates:** Automatically tags and filters listings by:
  - Location (`India (Location)`, `India (Remote)`, `Worldwide Remote`, `Visa Sponsorship`, `Region-Locked`)
  - Seniority & experience limit (`fresher` / `junior` / `mid` / `senior`, configurable `max_years_required`)
  - Spoken languages (filters non-English postings & unsupported language requirements)
  - Security clearance / citizenship dealbreakers
  - Off-target non-tech role titles
- **Multi-Source Job Ingestion (with Cross-Portal Deduplication):**
  - Free public remote APIs: **Remotive**, **Arbeitnow**, **RemoteOK**, **Jobicy**, **Himalayas**
  - Direct public ATS boards: **Greenhouse** (16 companies), **Lever** (10 companies), **Ashby** (10 companies)
  - Optional India job board scraping via **`python-jobspy`** (**Indeed & Glassdoor India**)
  - 1-click search links for **Naukri, LinkedIn India, Internshala, Wellfound, Unstop, Indeed India** + manual JD paste
- **Deterministic Matching + Must-Have vs. Nice-to-Have Breakdown:** Fact-checked keyword coverage (zero hallucinations), conservative scoring on sparse JDs, and cross-job **Skill-Gap Learning Roadmap**.
- **Interactive Resume Studio & Dual ATS PDF Templates:**
  - Review and edit **Headline**, **Summary** (optional local **Ollama**, e.g. `qwen2.5:3b`), **Categorized Skills**, and toggle individual **Experience, Projects, and Certifications** before exporting.
  - Pre-apply **Confirm Missing JD Skills** workflow (optional save back to Master Profile).
  - Two clean 1-page ReportLab PDF templates: **Executive Navy (Centered)** and **Classic Minimal (Left-Aligned ATS)**.
- **Form-Based Profile Editor + PDF Resume Import:** Edit your profile in a clean form (or raw JSON) and upload an existing PDF resume to bootstrap contact details and skills via `pypdf`.
- **Human-in-the-Loop Pre-Fill Assist (Optional Playwright):** Opens a visible Chromium window, pre-fills standard contact fields, attaches your tailored PDF resume, and **never auto-submits** — you review, solve any CAPTCHA, and click Submit yourself.

## Quick Start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`.

### Optional Add-ons
```powershell
# Enable Indeed & Glassdoor India job fetching
pip install python-jobspy

# Enable visible Chromium Pre-Fill Assist (manual submit)
pip install playwright
playwright install chromium

# Enable local AI summaries & cover notes (free, offline)
ollama pull qwen2.5:3b
```

## Run Tests

```powershell
pytest -v
```

## Privacy
Personal data (`data/profile.yaml`, `data/get_hired.db`, `data/exports/`, and `*.pdf`) is gitignored by default and stays strictly on your machine.

## License
MIT
