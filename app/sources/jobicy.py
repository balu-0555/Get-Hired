from __future__ import annotations

from typing import Any

import httpx

from app.sources.base import normalize_posting

JOBICY_URL = "https://jobicy.com/api/v2/remote-jobs"


async def fetch_jobicy(query: str = "", limit: int = 30) -> list[dict[str, Any]]:
    params: dict[str, Any] = {"count": min(max(limit, 1), 50)}
    if query.strip():
        params["tag"] = query.strip()
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        resp = await client.get(JOBICY_URL, params=params)
        resp.raise_for_status()
        payload = resp.json()

    jobs: list[dict[str, Any]] = []
    for item in payload.get("jobs", [])[:limit]:
        geo = str(item.get("jobGeo") or "Remote")
        sal_min = item.get("annualSalaryMin")
        sal_max = item.get("annualSalaryMax")
        currency = item.get("salaryCurrency") or ""
        salary = f"{currency} {sal_min}-{sal_max}".strip() if sal_min and sal_max else ""
        desc = item.get("jobDescription") or item.get("jobExcerpt") or ""
        jobs.append(
            normalize_posting(
                source="jobicy",
                unique_key=str(item.get("id") or item.get("url")),
                title=item.get("jobTitle", ""),
                company=item.get("companyName", "Unknown"),
                location=geo,
                url=item.get("url", ""),
                description=desc,
                remote_flag=True,
                salary=salary,
                posted_at=item.get("pubDate", ""),
            )
        )
    return jobs
