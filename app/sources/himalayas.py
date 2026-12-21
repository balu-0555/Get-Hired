from __future__ import annotations

from typing import Any

import httpx

from app.sources.base import normalize_posting

HIMALAYAS_URL = "https://himalayas.app/jobs/api"


async def fetch_himalayas(query: str = "", limit: int = 30) -> list[dict[str, Any]]:
    params: dict[str, Any] = {"limit": min(max(limit, 1), 50)}
    q_low = query.strip().lower()
    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        resp = await client.get(HIMALAYAS_URL, params=params)
        resp.raise_for_status()
        payload = resp.json()

    jobs: list[dict[str, Any]] = []
    for item in payload.get("jobs", []):
        title = str(item.get("title") or "")
        desc = str(item.get("description") or item.get("excerpt") or "")
        if q_low and q_low not in f"{title} {desc}".lower():
            continue
        restrictions = item.get("locationRestrictions") or []
        location = ", ".join(str(r) for r in restrictions) if restrictions else "Worldwide Remote"
        sal_min = item.get("minSalary")
        sal_max = item.get("maxSalary")
        currency = item.get("currency") or ""
        salary = f"{currency} {sal_min}-{sal_max}".strip() if sal_min and sal_max else ""
        jobs.append(
            normalize_posting(
                source="himalayas",
                unique_key=str(item.get("guid") or item.get("applicationLink") or title),
                title=title,
                company=item.get("companyName", "Unknown"),
                location=location,
                url=item.get("applicationLink") or "",
                description=desc,
                remote_flag=True,
                salary=salary,
                posted_at=str(item.get("pubDate", "")),
            )
        )
        if len(jobs) >= limit:
            break
    return jobs
