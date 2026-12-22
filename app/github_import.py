from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

import httpx

_GITHUB_HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "Get-Hired-Local/0.2",
}


def parse_github_target(raw: str) -> tuple[str, str]:
    """Parse a GitHub username, profile URL, or repo URL.

    Returns (owner, repo). `repo` is empty string for a profile/user URL.
    """
    text = (raw or "").strip()
    if not text:
        return "", ""
    if "github.com" not in text.lower() and re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", text):
        return text, ""
    if not text.startswith(("http://", "https://")):
        text = "https://" + text
    parsed = urlparse(text)
    if "github.com" not in (parsed.netloc or "").lower():
        return "", ""
    parts = [p for p in (parsed.path or "").split("/") if p]
    if not parts:
        return "", ""
    owner = parts[0]
    repo = parts[1].removesuffix(".git") if len(parts) >= 2 else ""
    return owner, repo


def _clean_readme_lines(markdown: str, max_lines: int = 2) -> list[str]:
    """Extract 1-2 short, factual description lines from a README without inventing metrics."""
    lines: list[str] = []
    for raw_ln in (markdown or "").splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        if ln.startswith(("#", "!", "[![", "<", "```", "|", "---", "***")):
            continue
        # Strip inline markdown formatting
        ln = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", ln)
        ln = ln.replace("**", "").replace("`", "").strip()
        ln = re.sub(r"^[\-\*\•]\s+", "", ln).strip()
        if len(ln) < 25 or len(ln) > 180:
            continue
        lines.append(ln.rstrip(".") + ".")
        if len(lines) >= max_lines:
            break
    return lines


def _repo_to_project_draft(repo: dict[str, Any], readme_text: str = "") -> dict[str, Any]:
    name = str(repo.get("name") or "").strip()
    desc = str(repo.get("description") or "").strip()
    html_url = str(repo.get("html_url") or "").strip()
    lang = str(repo.get("language") or "").strip()
    topics = [str(t).strip().replace("-", " ").title() for t in (repo.get("topics") or []) if str(t).strip()]

    tech: list[str] = []
    seen: set[str] = set()
    for t in ([lang] if lang else []) + topics:
        tl = t.lower()
        if tl not in seen:
            seen.add(tl)
            tech.append(t)

    bullets: list[str] = []
    if desc:
        bullets.append(desc.rstrip(".") + ".")
    for extra in _clean_readme_lines(readme_text, max_lines=2):
        if extra.lower() not in {b.lower() for b in bullets}:
            bullets.append(extra)
        if len(bullets) >= 2:
            break
    if not bullets and name:
        bullets.append(f"Open-source project built with {', '.join(tech[:3]) or 'documented source code'}.")

    return {
        "name": name,
        "link": html_url,
        "tech": tech[:8],
        "tracks": [],
        "bullets": bullets[:2],
        "stars": int(repo.get("stargazers_count") or 0),
        "updated_at": str(repo.get("pushed_at") or repo.get("updated_at") or "")[:10],
    }


async def import_github_projects(url_or_user: str, limit: int = 8) -> dict[str, Any]:
    """Fetch public GitHub repository metadata via official GitHub REST API for user review."""
    owner, repo_name = parse_github_target(url_or_user)
    if not owner:
        raise ValueError("Enter a valid GitHub username or URL (e.g. https://github.com/username or username/repo).")

    projects: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=12.0, headers=_GITHUB_HEADERS) as client:
        if repo_name:
            resp = await client.get(f"https://api.github.com/repos/{owner}/{repo_name}")
            if resp.status_code == 404:
                raise ValueError(f"Repository {owner}/{repo_name} not found (or private).")
            resp.raise_for_status()
            repos = [resp.json()]
        else:
            resp = await client.get(
                f"https://api.github.com/users/{owner}/repos",
                params={"sort": "updated", "per_page": min(max(limit * 2, 10), 30), "type": "owner"},
            )
            if resp.status_code == 404:
                raise ValueError(f"GitHub user '{owner}' not found.")
            resp.raise_for_status()
            all_repos = [r for r in resp.json() if isinstance(r, dict) and not r.get("fork")]
            all_repos.sort(key=lambda r: (int(r.get("stargazers_count") or 0), str(r.get("pushed_at") or "")), reverse=True)
            repos = all_repos[:max(1, min(limit, 12))]

        for r in repos:
            r_name = str(r.get("name") or "")
            readme_text = ""
            if r_name:
                try:
                    rm = await client.get(
                        f"https://api.github.com/repos/{owner}/{r_name}/readme",
                        headers={**_GITHUB_HEADERS, "Accept": "application/vnd.github.raw+json"},
                    )
                    if rm.status_code == 200:
                        readme_text = rm.text[:3000]
                except Exception:
                    pass
            projects.append(_repo_to_project_draft(r, readme_text))

    return {"owner": owner, "repo": repo_name, "projects": projects}
