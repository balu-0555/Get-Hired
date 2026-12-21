from __future__ import annotations

from typing import Any

import httpx

from app.sources.base import normalize_posting

ARBEITNOW_URL = "https://www.arbeitnow.com/api/job-board-api"


async def fetch_arbeitnow(query: str = "", limit: int = 30) -> list[dict[str, Any]]:
    q_low = query.strip().lower()
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        resp = await client.get(ARBEITNOW_URL)
        resp.raise_for_status()
        payload = resp.json()

    jobs: list[dict[str, Any]] = []
    for item in payload.get("data", []):
        title = str(item.get("title", ""))
        desc = str(item.get("description", ""))
        if q_low and q_low not in title.lower() and q_low not in desc.lower():
            continue
        jobs.append(
            normalize_posting(
                source="arbeitnow",
                unique_key=str(item.get("slug") or item.get("url")),
                title=title,
                company=item.get("company_name", "Unknown"),
                location=item.get("location", ""),
                url=item.get("url", ""),
                description=desc,
                remote_flag=bool(item.get("remote")),
                visa_flag=bool(item.get("visa_sponsorship")),
                posted_at=str(item.get("created_at", "")),
            )
        )
        if len(jobs) >= limit:
            break
    return jobs
