from __future__ import annotations

import re
from typing import Any

# Entry-level Indian & global fresher synonyms expanded per role track
ENTRY_SYNONYMS: tuple[str, ...] = ("trainee", "GET", "associate", "apprentice", "junior")

_GENERIC_STOP = {
    "engineer", "engineering", "developer", "analyst", "specialist",
    "fresher", "freshers", "intern", "internship", "entry", "level",
    "and", "or", "the", "for", "with", "in", "role", "roles",
}


def _track_anchor(track: dict[str, Any]) -> str:
    """Pick a concise anchor term for a role track (e.g. 'QA', 'Cybersecurity', 'Full-Stack')."""
    name = str(track.get("name") or "").strip()
    if name:
        head = re.split(r"[/|•–—]", name)[0].strip()
        words = [w for w in re.split(r"\s+", head) if w and w.lower() not in _GENERIC_STOP]
        if words:
            return words[0]
        return head.split()[0] if head.split() else ""
    kws = track.get("keywords") or []
    return str(kws[0]).strip() if kws else ""


def expand_queries_by_track(
    base_query: str,
    profile: dict[str, Any],
    max_queries: int = 12,
) -> dict[str, Any]:
    """Expand a search query across the user's role tracks using trainee/GET/associate/apprentice/junior.

    Returns:
      {
        "base_query": str,
        "synonyms": list[str],
        "by_track": {track_id: {"track_name": str, "anchor": str, "queries": list[str]}},
        "queries": list[str],   # deduplicated list capped at max_queries
      }
    """
    cleaned_base = " ".join((base_query or "").strip().split())
    tracks = profile.get("role_tracks") or []

    all_queries: list[str] = []
    seen_low: set[str] = set()

    def _add(q: str) -> None:
        qn = " ".join(q.strip().split())
        if not qn:
            return
        ql = qn.lower()
        if ql not in seen_low:
            seen_low.add(ql)
            all_queries.append(qn)

    if cleaned_base:
        _add(cleaned_base)

    # Strip "fresher" when generating synonym variants so we don't produce "qa fresher trainee"
    stem = re.sub(r"\bfreshers?\b", "", cleaned_base, flags=re.IGNORECASE).strip()

    by_track: dict[str, dict[str, Any]] = {}
    if tracks:
        for t in tracks:
            tid = str(t.get("id") or t.get("name") or "track").strip()
            tname = str(t.get("name") or tid).strip()
            anchor = _track_anchor(t)
            if not anchor:
                continue
            t_queries = [f"{anchor} {syn}" for syn in ENTRY_SYNONYMS]
            by_track[tid] = {
                "track_name": tname,
                "anchor": anchor,
                "queries": t_queries,
            }
        # Round-robin across tracks so every track gets represented before max_queries cap
        for syn_idx in range(len(ENTRY_SYNONYMS)):
            for tid, info in by_track.items():
                if syn_idx < len(info["queries"]):
                    _add(info["queries"][syn_idx])
    elif stem:
        t_queries = [f"{stem} {syn}" for syn in ENTRY_SYNONYMS]
        by_track["default"] = {
            "track_name": stem.title(),
            "anchor": stem,
            "queries": t_queries,
        }
        for q in t_queries:
            _add(q)
    else:
        for syn in ENTRY_SYNONYMS:
            _add(syn)

    return {
        "base_query": cleaned_base,
        "synonyms": list(ENTRY_SYNONYMS),
        "by_track": by_track,
        "queries": all_queries[:max(1, max_queries)],
    }
