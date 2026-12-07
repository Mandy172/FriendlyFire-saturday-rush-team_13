"""Settings in one place.

Secrets (GEMINI_API_KEY, OWNER_PASSWORD) are read on the server only: from st.secrets first (.streamlit/secrets.toml
or the host's secrets), then from an environment variable of the same name. They are never sent to the browser.
Plain settings come from environment variables with safe defaults. See .env.example and
.streamlit/secrets.toml.example for the names (placeholders only).
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent

SECRET_NAMES = ("GEMINI_API_KEY", "OWNER_PASSWORD")


def _env_path(name: str, default: Path) -> Path:
    value = os.environ.get(name, "").strip()
    return Path(value).expanduser() if value else default


# SQLite file for enquiries, holds and customers. PAWNA_DB_PATH overrides it (e.g. a temp file in CI).
DB_PATH: Path = _env_path("PAWNA_DB_PATH", ROOT / "enquiries.db")
# Operator data (read only).
DATA_PATH: Path = ROOT / "data" / "resort.json"
# Log level for the app's structured logs (DEBUG, INFO, WARNING, ERROR).
LOG_LEVEL: str = os.environ.get("PAWNA_LOG_LEVEL", "INFO").upper()
# JSON logs (one object per line) when true; readable text otherwise.
LOG_JSON: bool = os.environ.get("PAWNA_LOG_JSON", "").strip().lower() in ("1", "true", "yes")


def secret(name: str) -> str | None:
    """A secret by name: st.secrets first, then the environment. None when missing or empty."""
    value = None
    try:
        import streamlit as st

        value = st.secrets[name]
    except Exception:  # no secrets file, key missing, or Streamlit not running
        value = None
    if not (isinstance(value, str) and value):
        value = os.environ.get(name) or None
    return value if isinstance(value, str) and value else None


def require_secret(name: str) -> str:
    """Like secret(), but raises KeyError with the name (never the value) when it is missing."""
    value = secret(name)
    if value is None:
        raise KeyError(f"{name} is not set (add it to .streamlit/secrets.toml or the environment)")
    return value
