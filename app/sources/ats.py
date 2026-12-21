from __future__ import annotations

from typing import Any

import httpx

from app.sources.base import normalize_posting

# Curated public Greenhouse boards known to hire globally/remote or in India.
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

# Curated public Lever career boards (free JSON API, zero key required)
DEFAULT_LEVER_BOARDS = [
    "netflix",
    "spotify",
    "palantir",
    "meesho",
    "cred",
    "zeta",
    "slice",
    "hevodata",
    "drata",
    "linear",
]

# Curated public Ashby career boards (free JSON API, zero key required)
DEFAULT_ASHBY_BOARDS = [
    "ramp",
    "notion",
    "linear",
    "supabase",
    "retool",
    "render",
    "vercel",
    "langchain",
    "openai",
    "perplexity",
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


async def fetch_lever(
    query: str = "",
    limit: int = 30,
    boards: list[str] | None = None,
) -> list[dict[str, Any]]:
    q_low = query.strip().lower()
    target_boards = boards or DEFAULT_LEVER_BOARDS
    jobs: list[dict[str, Any]] = []

    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        for board in target_boards:
            if len(jobs) >= limit:
                break
            try:
                resp = await client.get(
                    f"https://api.lever.co/v0/postings/{board}",
                    params={"mode": "json"},
                )
                if resp.status_code != 200:
                    continue
                items = resp.json()
                if not isinstance(items, list):
                    continue
            except Exception:
                continue

            for item in items:
                title = str(item.get("text") or "")
                cats = item.get("categories") or {}
                loc = str(cats.get("location") or "")
                desc = str(item.get("descriptionPlain") or item.get("description") or "")
                lists = item.get("lists") or []
                for blk in lists:
                    if isinstance(blk, dict):
                        desc += f"\n{blk.get('text', '')}\n{blk.get('content', '')}"
                if q_low and q_low not in f"{title} {loc} {desc}".lower():
                    continue
                workplace = str(item.get("workplaceType") or "").lower()
                is_remote = workplace == "remote" or "remote" in loc.lower()
                jobs.append(
                    normalize_posting(
                        source=f"lever:{board}",
                        unique_key=f"{board}:{item.get('id')}",
                        title=title,
                        company=board.replace("-", " ").title(),
                        location=loc,
                        url=item.get("hostedUrl") or "",
                        description=desc,
                        remote_flag=is_remote,
                        posted_at=str(item.get("createdAt") or ""),
                    )
                )
                if len(jobs) >= limit:
                    break
    return jobs


async def fetch_ashby(
    query: str = "",
    limit: int = 30,
    boards: list[str] | None = None,
) -> list[dict[str, Any]]:
    q_low = query.strip().lower()
    target_boards = boards or DEFAULT_ASHBY_BOARDS
    jobs: list[dict[str, Any]] = []

    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        for board in target_boards:
            if len(jobs) >= limit:
                break
            try:
                resp = await client.get(
                    f"https://api.ashbyhq.com/posting-api/job-board/{board}",
                )
                if resp.status_code != 200:
                    continue
                data = resp.json()
            except Exception:
                continue

            for item in data.get("jobs", []):
                title = str(item.get("title") or "")
                loc = str(item.get("location") or "")
                desc = str(item.get("descriptionPlain") or item.get("descriptionHtml") or "")
                if q_low and q_low not in f"{title} {loc} {desc}".lower():
                    continue
                is_remote = bool(item.get("isRemote")) or "remote" in loc.lower()
                jobs.append(
                    normalize_posting(
                        source=f"ashby:{board}",
                        unique_key=f"{board}:{item.get('id')}",
                        title=title,
                        company=board.replace("-", " ").title(),
                        location=loc,
                        url=item.get("jobUrl") or item.get("applyUrl") or "",
                        description=desc,
                        remote_flag=is_remote,
                        posted_at=str(item.get("publishedAt") or ""),
                    )
                )
                if len(jobs) >= limit:
                    break
    return jobs
