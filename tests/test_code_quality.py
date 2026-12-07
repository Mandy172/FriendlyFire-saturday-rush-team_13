"""Code-quality phase: config and secrets, structured logs without secrets or phones, the seed script, module sizes,
and that the split packages keep every old import working."""
import json
import logging
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import config
import db
import logs
from scripts.seed_demo import seed
from tests._env import ROOT


class Config(unittest.TestCase):
    def test_db_path_from_environment(self):
        with mock.patch.dict(os.environ, {"PAWNA_DB_PATH": "/tmp/somewhere/demo.db"}):
            self.assertEqual(config._env_path("PAWNA_DB_PATH", Path("x.db")), Path("/tmp/somewhere/demo.db"))
        with mock.patch.dict(os.environ, {"PAWNA_DB_PATH": ""}):
            self.assertEqual(config._env_path("PAWNA_DB_PATH", Path("x.db")), Path("x.db"))

    def test_tests_never_see_real_secrets(self):
        # tests/_env.py points Streamlit at an empty secrets file; only booleans are compared, never values.
        self.assertTrue(config.secret("OWNER_PASSWORD") is None)
        self.assertTrue(config.secret("GEMINI_API_KEY") is None)

    def test_secret_falls_back_to_environment(self):
        with mock.patch.dict(os.environ, {"OWNER_PASSWORD": "from-env-1234"}):
            self.assertTrue(config.secret("OWNER_PASSWORD") == "from-env-1234")
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GEMINI_API_KEY", None)
            with self.assertRaises(KeyError) as caught:
                config.require_secret("GEMINI_API_KEY")
            self.assertIn("GEMINI_API_KEY", str(caught.exception))

    def test_examples_hold_placeholders_only(self):
        for name in (".env.example", ".streamlit/secrets.toml.example"):
            text = (ROOT / name).read_text()
            self.assertIn("GEMINI_API_KEY", text)
            self.assertIn("OWNER_PASSWORD", text)
            self.assertNotRegex(text, r"AIza[0-9A-Za-z_-]{10,}")  # no real-looking Google key
            self.assertIn("your-gemini-api-key-here", text)

    def test_secrets_are_ignored_by_git(self):
        ignored = (ROOT / ".gitignore").read_text()
        for pattern in (".env", ".streamlit/secrets.toml", "*.db", ".DS_Store"):
            self.assertIn(pattern, ignored)


class Logging(unittest.TestCase):
    def test_redact_removes_secrets_and_masks_phones(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key-abcdef123"}):
            text = logs.redact("key=test-key-abcdef123 phone 9876543210 or +91 98765 43210")
        self.assertNotIn("test-key-abcdef123", text)
        self.assertNotIn("9876543210", text)
        self.assertIn("98XXXXX210", text)

    def test_handler_writes_redacted_json(self):
        record = logging.LogRecord("pawna.chat", logging.INFO, __file__, 1, "customer 9876543210 asked", (), None)
        logs.RedactFilter().filter(record)
        entry = json.loads(logs.JsonFormatter().format(record))
        self.assertEqual(entry["logger"], "pawna.chat")
        self.assertEqual(entry["message"], "customer 98XXXXX210 asked")


class SeedDemo(unittest.TestCase):
    def tearDown(self):
        db.DB_PATH = _saved_path

    def test_seed_then_refuse_then_reset(self):
        path = Path(tempfile.mkdtemp()) / "seed.db"
        counts = seed(path, reset=True)
        self.assertEqual(counts, {"confirmed_by_data": 1, "confirmed_by_owner": 1, "needs_owner": 2, "open": 1})
        with self.assertRaises(RuntimeError):
            seed(path)
        self.assertEqual(seed(path, reset=True), counts)
        rows = db.list_enquiries()
        self.assertTrue(any(r["request_kind"] == "cancel" for r in rows))
        for r in rows:  # demo numbers only, never a real-looking customer
            self.assertTrue(r["phone"].startswith("90000000"))

    def test_holds_respect_capacity(self):
        seed(Path(tempfile.mkdtemp()) / "seed.db", reset=True)
        from chat_logic import DATA
        for activity in DATA["activities"]:
            for slot in activity["slots"]:
                self.assertGreaterEqual(db.slot_availability(activity["id"], slot)["remaining"], 0)


_saved_path = db.DB_PATH


class Structure(unittest.TestCase):
    def test_no_module_over_about_400_lines(self):
        files = [p for pat in ("*.py", "enquiry/*.py", "db/*.py", "ui/*.py", "squad/*.py", "pages/*.py", "scripts/*.py")
                 for p in ROOT.glob(pat)]
        too_big = {p.name: n for p in files if (n := len(p.read_text().splitlines())) > 470}
        self.assertEqual(too_big, {})

    def test_old_imports_still_work(self):
        import chat_logic
        import squad_story
        import ui
        for module, names in ((chat_logic, ("get_reply_details", "guard_reply", "check_rules", "save_enquiry", "TurnLog",
                                            "DATA", "chat_facts", "slot_cards", "story_reply", "_log")),
                              (db, ("DB_PATH", "connect", "init_db", "mask_phone", "confirm_by_owner", "upsert_customer")),
                              (ui, ("CSS", "CREAM", "inject_css", "header_html", "booking_card_html", "contrast_ratio")),
                              (squad_story, ("build_plan", "story_html", "render_card", "STORY_CSS", "FOOTER"))):
            for name in names:
                self.assertTrue(hasattr(module, name), f"{module.__name__}.{name}")

    def test_ci_runs_lint_tests_and_smoke(self):
        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
        for step in ("ruff check .", "python -m unittest discover -s tests -t .", "python scripts/smoke_check.py"):
            self.assertIn(step, workflow)
        self.assertIn("push:", workflow)


if __name__ == "__main__":
    unittest.main()
