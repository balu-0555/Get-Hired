from __future__ import annotations

from typing import Any

import httpx

from app.sources.base import normalize_posting

REMOTIVE_URL = "https://remotive.com/api/remote-jobs"


async def fetch_remotive(query: str = "", limit: int = 30) -> list[dict[str, Any]]:
    params: dict[str, Any] = {"limit": limit}
    if query.strip():
        params["search"] = query.strip()
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        resp = await client.get(REMOTIVE_URL, params=params)
        resp.raise_for_status()
        payload = resp.json()

    jobs: list[dict[str, Any]] = []
    for item in payload.get("jobs", [])[:limit]:
        jobs.append(
            normalize_posting(
                source="remotive",
                unique_key=str(item.get("id") or item.get("url")),
                title=item.get("title", ""),
                company=item.get("company_name", "Unknown"),
                location=item.get("candidate_required_location", "Remote"),
                url=item.get("url", ""),
                description=item.get("description", ""),
                remote_flag=True,
                salary=item.get("salary", ""),
                posted_at=item.get("publication_date", ""),
            )
        )
    return jobs
