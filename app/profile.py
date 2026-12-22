from __future__ import annotations

import shutil
from typing import Any

import yaml

from app.config import PROFILE_EXAMPLE_PATH, PROFILE_PATH, ensure_dirs


def load_profile() -> dict[str, Any]:
    ensure_dirs()
    if not PROFILE_PATH.exists():
        if PROFILE_EXAMPLE_PATH.exists():
            shutil.copyfile(PROFILE_EXAMPLE_PATH, PROFILE_PATH)
        else:
            return default_profile()
    with PROFILE_PATH.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return _normalize_profile(data)


from datetime import datetime, timezone

def save_profile(profile: dict[str, Any]) -> dict[str, Any]:
    ensure_dirs()
    # Keep timestamped backups outside git so repeated saves never overwrite the previous backup.
    if PROFILE_PATH.exists():
        backup_dir = PROFILE_PATH.parent / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ_%f")
        backup_path = backup_dir / f"profile_{stamp}.yaml.bak"
        shutil.copyfile(PROFILE_PATH, backup_path)
    normalized = _normalize_profile(profile)
    with PROFILE_PATH.open("w", encoding="utf-8") as fh:
        yaml.safe_dump(normalized, fh, sort_keys=False, allow_unicode=True)
    return normalized


def flatten_skills(profile: dict[str, Any]) -> list[str]:
    skills_block = profile.get("skills") or {}
    seen: dict[str, str] = {}
    if isinstance(skills_block, dict):
        for group in skills_block.values():
            if isinstance(group, list):
                for item in group:
                    text = str(item).strip()
                    if text and text.lower() not in seen:
                        seen[text.lower()] = text
    elif isinstance(skills_block, list):
        for item in skills_block:
            text = str(item).strip()
            if text and text.lower() not in seen:
                seen[text.lower()] = text
    return list(seen.values())


def _normalize_profile(data: dict[str, Any]) -> dict[str, Any]:
    base = default_profile()
    for key in ("identity", "preferences"):
        if isinstance(data.get(key), dict):
            base[key] = {**base[key], **data[key]}
        elif key in data:
            base[key] = data[key]
    # Keep user-defined skill categories EXACTLY as provided (never inject hardcoded empty headings!)
    if isinstance(data.get("skills"), dict):
        base["skills"] = {
            str(k).strip(): [str(item).strip() for item in v if str(item).strip()]
            for k, v in data["skills"].items()
            if str(k).strip() and isinstance(v, list)
        }
    elif "skills" in data:
        base["skills"] = data["skills"]
    for key in ("role_tracks", "education", "projects", "experience", "certifications", "core_skills", "never_on_resumes"):
        if isinstance(data.get(key), list):
            base[key] = data[key]
    return base


def default_profile() -> dict[str, Any]:
    return {
        "identity": {
            "full_name": "Your Name",
            "email": "you@example.com",
            "phone": "",
            "location": "Bengaluru, India",
            "linkedin": "",
            "github": "",
            "portfolio": "",
            "summary": "",
        },
        "preferences": {
            "experience_level": "fresher",
            "max_years_required": 2,
            "home_country": "India",
            "preferred_cities": ["Bengaluru", "Hyderabad", "Pune", "Chennai", "Mumbai"],
            "include_india_remote": True,
            "include_worldwide_remote": True,
            "include_visa_sponsorship": True,
        },
        "skills": {
            "languages": [],
            "frameworks": [],
            "databases_and_tools": [],
            "data_and_ai": [],
            "fundamentals": [],
        },
        "core_skills": [],
        "never_on_resumes": [],
        "role_tracks": [],
        "education": [],
        "projects": [],
        "experience": [],
        "certifications": [],
    }
