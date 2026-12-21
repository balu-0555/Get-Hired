from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("GET_HIRED_DATA_DIR", str(BASE_DIR / "data")))
STATIC_DIR = BASE_DIR / "static"
EXPORTS_DIR = DATA_DIR / "exports"

DB_PATH = Path(os.getenv("GET_HIRED_DB_PATH", str(DATA_DIR / "get_hired.db")))
PROFILE_PATH = DATA_DIR / "profile.yaml"
PROFILE_EXAMPLE_PATH = DATA_DIR / "profile.example.yaml"

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "")


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
