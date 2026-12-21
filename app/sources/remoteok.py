from __future__ import annotations

from typing import Any

import httpx

from app.sources.base import normalize_posting

REMOTEOK_URL = "https://remoteok.com/api"


async def fetch_remoteok(query: str = "", limit: int = 30) -> list[dict[str, Any]]:
    q_low = query.strip().lower()
    headers = {"User-Agent": "Get-Hired-Local-App/1.0"}
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True, headers=headers) as client:
        resp = await client.get(REMOTEOK_URL)
        resp.raise_for_status()
        payload = resp.json()

    jobs: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict) or not item.get("position"):
            continue
        title = str(item.get("position", ""))
        desc = str(item.get("description", ""))
        tags = " ".join(str(t) for t in item.get("tags", []))
        if q_low and q_low not in f"{title} {desc} {tags}".lower():
            continue
        salary_min = item.get("salary_min")
        salary_max = item.get("salary_max")
        salary = f"${salary_min:,} - ${salary_max:,}" if salary_min and salary_max else ""
        jobs.append(
            normalize_posting(
                source="remoteok",
                unique_key=str(item.get("id") or item.get("url")),
                title=title,
                company=item.get("company", "Unknown"),
                location=item.get("location", "Remote"),
                url=item.get("url", ""),
                description=f"{desc}\nTags: {tags}",
                remote_flag=True,
                salary=salary,
                posted_at=item.get("date", ""),
            )
        )
        if len(jobs) >= limit:
            break
    return jobs
