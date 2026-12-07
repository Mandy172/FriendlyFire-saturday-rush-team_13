"""Smoke check: every module imports, and every page renders headless without an exception (Streamlit AppTest,
a temp database seeded with the demo data, no network, no API key, no secrets file needed).

    python scripts/smoke_check.py
"""
from __future__ import annotations

import importlib
import logging
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PAWNA_DB_PATH", str(Path(tempfile.mkdtemp(prefix="pawna-smoke-")) / "smoke.db"))
os.environ.setdefault("PAWNA_LOG_LEVEL", "ERROR")
os.environ.setdefault("STREAMLIT_LOGGER_LEVEL", "error")
logging.getLogger("streamlit").setLevel(logging.ERROR)
for _name in ("GEMINI_API_KEY", "OWNER_PASSWORD"):  # no real secrets: the check must pass without them
    os.environ.pop(_name, None)

MODULES = ["config", "logs", "db", "db.store", "chat_logic", "tone", "ui", "squad_story", "voice", "auth", "owner_view"]


def check(name: str, ok: bool, detail: str = "") -> bool:
    """Print one result line."""
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + (f": {detail}" if detail else ""))
    return ok


def main() -> int:
    """Run every check; exit code 1 if any failed."""
    from streamlit import config as st_config

    # Never read the real .streamlit/secrets.toml: an empty, non-existent secrets file instead.
    st_config.set_option("secrets.files", [str(Path(os.environ["PAWNA_DB_PATH"]).parent / "no-secrets.toml")])
    results = []
    for name in MODULES:
        try:
            importlib.import_module(name)
            results.append(check(f"import {name}", True))
        except Exception as e:  # report and continue
            results.append(check(f"import {name}", False, f"{type(e).__name__}: {e}"))

    from scripts.seed_demo import seed
    counts = seed(Path(os.environ["PAWNA_DB_PATH"]), reset=True)
    results.append(check("seed demo data", sum(counts.values()) == 5, str(counts)))

    from streamlit.testing.v1 import AppTest

    pages = [
        ("app.py (login)", "app.py", {}),
        ("login page", "pages/login.py", {}),
        ("chat page (customer)", "pages/chat.py", {"role": "customer", "phone": "9000000001", "name": "Demo Customer A",
                                                   "returning": True}),
        ("owner dashboard", "pages/owner.py", {"role": "owner"}),
    ]
    for label, path, state in pages:
        at = AppTest.from_file(str(ROOT / path), default_timeout=60)
        at.secrets["OWNER_PASSWORD"] = "smoke-check-only"
        for key, value in state.items():
            at.session_state[key] = value
        try:
            at.run()
            errors = [e.message for e in at.exception]
            results.append(check(label, not errors, "; ".join(errors)[:300]))
        except Exception as e:
            results.append(check(label, False, f"{type(e).__name__}: {e}"))
    failed = results.count(False)
    print(f"\n{len(results) - failed}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
