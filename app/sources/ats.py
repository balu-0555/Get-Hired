from __future__ import annotations

import asyncio
from typing import Any

import httpx

from app.sources.base import normalize_posting, query_matches_text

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

MAX_CONCURRENT_BOARDS = 8


async def _fetch_all_boards(
    boards: list[str],
    worker: Any,
    limit: int,
) -> tuple[list[dict[str, Any]], list[str]]:
    sem = asyncio.Semaphore(MAX_CONCURRENT_BOARDS)
    errors: list[str] = []

    async def _run(board: str) -> list[dict[str, Any]]:
        async with sem:
            try:
                return await worker(board)
            except Exception as exc:
                errors.append(f"{board}: {type(exc).__name__}")
                return []

    results = await asyncio.gather(*(_run(b) for b in boards))
    jobs: list[dict[str, Any]] = []
    for batch in results:
        for item in batch:
            jobs.append(item)
            if len(jobs) >= limit:
                return jobs, errors
    return jobs, errors


async def fetch_greenhouse(
    query: str = "",
    limit: int = 30,
    boards: list[str] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    target_boards = boards or DEFAULT_GREENHOUSE_BOARDS
    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
        async def worker(board: str) -> list[dict[str, Any]]:
            resp = await client.get(
                f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs",
                params={"content": "true"},
            )
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}")
            data = resp.json()
            out: list[dict[str, Any]] = []
            for item in data.get("jobs", []):
                title = str(item.get("title") or "")
                loc = str((item.get("location") or {}).get("name") or "")
                content = str(item.get("content") or "")
                if not query_matches_text(query, f"{title} {loc} {content}"):
                    continue
                is_remote = any(k in loc.lower() for k in ("remote", "worldwide", "anywhere"))
                out.append(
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
            return out

        return await _fetch_all_boards(target_boards, worker, limit)


async def fetch_lever(
    query: str = "",
    limit: int = 30,
    boards: list[str] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    target_boards = boards or DEFAULT_LEVER_BOARDS
    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
        async def worker(board: str) -> list[dict[str, Any]]:
            resp = await client.get(
                f"https://api.lever.co/v0/postings/{board}",
                params={"mode": "json"},
            )
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}")
            items = resp.json()
            if not isinstance(items, list):
                return []
            out: list[dict[str, Any]] = []
            for item in items:
                title = str(item.get("text") or "")
                cats = item.get("categories") or {}
                loc = str(cats.get("location") or "")
                desc = str(item.get("descriptionPlain") or item.get("description") or "")
                for blk in item.get("lists") or []:
                    if isinstance(blk, dict):
                        desc += f"\n{blk.get('text', '')}\n{blk.get('content', '')}"
                if not query_matches_text(query, f"{title} {loc} {desc}"):
                    continue
                workplace = str(item.get("workplaceType") or "").lower()
                is_remote = workplace == "remote" or "remote" in loc.lower()
                out.append(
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
            return out

        return await _fetch_all_boards(target_boards, worker, limit)


async def fetch_ashby(
    query: str = "",
    limit: int = 30,
    boards: list[str] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    target_boards = boards or DEFAULT_ASHBY_BOARDS
    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
        async def worker(board: str) -> list[dict[str, Any]]:
            resp = await client.get(f"https://api.ashbyhq.com/posting-api/job-board/{board}")
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}")
            data = resp.json()
            out: list[dict[str, Any]] = []
            for item in data.get("jobs", []):
                title = str(item.get("title") or "")
                loc = str(item.get("location") or "")
                desc = str(item.get("descriptionPlain") or item.get("descriptionHtml") or "")
                if not query_matches_text(query, f"{title} {loc} {desc}"):
                    continue
                is_remote = bool(item.get("isRemote")) or "remote" in loc.lower()
                out.append(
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
            return out

        return await _fetch_all_boards(target_boards, worker, limit)
