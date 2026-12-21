from __future__ import annotations

import asyncio
from typing import Any

from app.sources.base import normalize_posting


def _scrape_sync(query: str, limit: int, location: str, country_indeed: str) -> list[dict[str, Any]]:
    try:
        from jobspy import scrape_jobs
    except ImportError as exc:
        raise RuntimeError(
            "Optional package 'python-jobspy' is not installed. Run: pip install python-jobspy"
        ) from exc

    search_term = query.strip() or "software engineer intern fresher"
    df = scrape_jobs(
        site_name=["indeed", "glassdoor"],
        search_term=search_term,
        location=location,
        results_wanted=min(max(limit, 5), 40),
        hours_old=336,
        country_indeed=country_indeed,
    )

    jobs: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        title = str(row.get("title") or "")
        company = str(row.get("company") or "Unknown")
        loc = str(row.get("location") or location)
        url = str(row.get("job_url") or "")
        desc = str(row.get("description") or "")
        site = str(row.get("site") or "jobspy")
        is_remote = bool(row.get("is_remote")) or "remote" in loc.lower()
        posted = str(row.get("date_posted") or "")
        min_amt = row.get("min_amount")
        max_amt = row.get("max_amount")
        curr = str(row.get("currency") or "")
        salary = ""
        if min_amt and max_amt and str(min_amt) != "nan" and str(max_amt) != "nan":
            salary = f"{curr} {min_amt}-{max_amt}".strip()

        jobs.append(
            normalize_posting(
                source=f"jobspy:{site}",
                unique_key=url or f"{site}:{company}:{title}:{loc}",
                title=title,
                company=company,
                location=loc,
                url=url,
                description=desc,
                remote_flag=is_remote,
                salary=salary,
                posted_at=posted,
            )
        )
    return jobs


async def fetch_jobspy(
    query: str = "",
    limit: int = 20,
    location: str = "India",
    country_indeed: str = "India",
) -> list[dict[str, Any]]:
    return await asyncio.to_thread(_scrape_sync, query, limit, location, country_indeed)
