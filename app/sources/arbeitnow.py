from __future__ import annotations

from typing import Any

import httpx

from app.sources.base import normalize_posting, query_matches_text

ARBEITNOW_URL = "https://www.arbeitnow.com/api/job-board-api"


async def fetch_arbeitnow(query: str = "", limit: int = 30) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        resp = await client.get(ARBEITNOW_URL)
        resp.raise_for_status()
        payload = resp.json()

    jobs: list[dict[str, Any]] = []
    for item in payload.get("data", []):
        title = str(item.get("title", ""))
        desc = str(item.get("description", ""))
        if not query_matches_text(query, f"{title} {desc}"):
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
