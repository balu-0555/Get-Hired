# Changelog

All notable changes to Get-Hired are documented here following [Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-12-22 — M1: Finish the Core

### Added
- Skills section now automatically includes **core skills + JD matches + every skill used in selected items** (max 4 lines, grouped by category, never empty).
- Projects and certificates are ranked strictly by JD relevance; irrelevant certificates and zero-overlap projects are omitted automatically.
- Summary generator rewritten to omit degree, CGPA, and filler words and lead with **one concrete numeric fact** from selected items (never mentioning the target company).
- Automatic 1-page space fill: when selected items fit comfortably on 1 page with spare room, PDF generation promotes a 3rd approved bullet per item (falling back to 2 bullets if it would overflow).
- Added `RULES_VERSION` (bumped to `"2"`) to `score_hash` with startup auto-rescore and `timeout=30.0` on SQLite connections.
- Added `test_m1_core_resume_two_pdfs_and_bond_speed` using a 100% fake sample profile (`Alex Rivera` / `example.com`) verifying 1-page Support & MLOps PDFs.

### Changed
- Rewrote `BOND_RE` in `app/fresher_meta.py` to remove `.{0,40}` backtracking.
- Precompiled all skill, language, and eligibility regexes once per module load and switched `_rescore_all_jobs()` to a single batched `executemany` UPDATE.

## [0.1.0] - 2026-12-21
- Initial local-first MVP: eligibility gates, fresher metadata & scam signals, Design v2 light/dark UI, Resume Studio with live PDF preview, query expansion, posting age filters, verdict feedback logger, searchable multi-select location picker, and SQLite-persisted verdicts.
