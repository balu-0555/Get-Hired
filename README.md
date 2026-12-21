# Get-Hired

Local-first, privacy-friendly job search, eligibility filtering, skill-gap analysis, and fact-guarded resume tailoring—built for **freshers and experienced developers** targeting **India**, **Worldwide Remote**, and **Visa Sponsorship** roles across **multiple role tracks**.

## Why Get-Hired?
- **No Frankenstein stack:** One clean Python (`FastAPI` + `SQLite`) app with zero Docker or paid API keys required.
- **Eligibility Gates (no more useless spam):** Automatically classifies every listing as `India`, `India Remote`, `Worldwide Remote`, `Visa Sponsorship`, or `Region-Locked`, and flags seniority (`Intern/Fresher` vs `Mid/Senior`).
- **Multi-Track Role Profiles:** Target multiple roles (e.g., Backend, Full-Stack, Data/AI) from a single verified Master Profile.
- **Deterministic Matching + Skill-Gap Roadmap:** Shows exact matched/missing skills from the JD (zero hallucinations) and aggregates missing skills across your matched jobs so you know *what to learn next*.
- **Fact-Guarded Resume PDF & Optional Ollama:** Generates clean 1-page ATS-readable PDFs via ReportLab. Optionally uses local **Ollama** to polish summaries and cover notes strictly using facts from your profile.

## Quick Start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000` in your browser.

## Run Tests

```powershell
pytest
```

## License
MIT
