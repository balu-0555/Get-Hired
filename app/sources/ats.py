from __future__ import annotations

from typing import Any

import httpx

from app.sources.base import normalize_posting

# Curated public Greenhouse boards known to hire globally/remote or in India.
# Users can expand this list with any company's Greenhouse board token!
DEFAULT_GREENHOUSE_BOARDS = [
    "gitlab",
    "canonical",
    "automattic",
    "postman",
    "browserstack",
    "razorpay",
    "atlassian",
    "databricks",
    "elastic",
    "twilio",
    "mongodb",
    "cloudflare",
    "grafana",
    "datadog",
    "stripe",
    "hashicorp",
]


async def fetch_greenhouse(
    query: str = "",
    limit: int = 30,
    boards: list[str] | None = None,
) -> list[dict[str, Any]]:
    q_low = query.strip().lower()
    target_boards = boards or DEFAULT_GREENHOUSE_BOARDS
    jobs: list[dict[str, Any]] = []

    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        for board in target_boards:
            if len(jobs) >= limit:
                break
            try:
                resp = await client.get(
                    f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
                    params={"content": "true"},
                )
                if resp.status_code != 200:
                    continue
                data = resp.json()
            except Exception:
                continue

            for item in data.get("jobs", []):
                title = str(item.get("title") or "")
                loc = str((item.get("location") or {}).get("name") or "")
                content = str(item.get("content") or "")
                haystack = f"{title} {loc} {content}".lower()
                if q_low and q_low not in haystack:
                    continue
                is_remote = "remote" in loc.lower() or "worldwide" in loc.lower() or "anywhere" in loc.lower()
                jobs.append(
                    normalize_posting(
                        source=f"greenhouse:{board}",
                        unique_key=f"{board}:{item.get('id')}",
                        title=title,
                        company=board.replace("-", " ").title(),
                        location=loc,
                        url=item.get("absolute_url") or "",
                        description=content,
                        remote_flag=is_remote,
                        posted_at=str(item.get("updated_at") or ""),
                    )
                )
                if len(jobs) >= limit:
                    break
    return jobs
