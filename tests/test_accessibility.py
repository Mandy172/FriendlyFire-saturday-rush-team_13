"""Phase 2 polish: Squad Story labels and contrast, voice panel (permission prompt, recording state, blocked mic,
no API key in the browser) and the login page (roles and validation messages)."""
import re
import unittest

import squad_story as story
import ui
from tests import _env  # noqa: F401  (temp database)
from tests._env import ROOT

VOICE_DIR = ROOT / "voice_call"


def plan():
    return story.build_plan(["rafting"], 4, "2026-12-12", "11:00", held=4)


class StoryLabels(unittest.TestCase):
    def setUp(self):
        self.doc = story.story_html(plan(), "Raft Rats")

    def test_kept_labels(self):
        self.assertIn("Made by Team Friendly Fire", self.doc)
        self.assertIn("for fun, not real data", self.doc)
        self.assertIn(story.NOT_BOOKED, story.booking_note(plan()))
        confirmed = story.build_plan(["rafting"], 4, "2026-12-12", "11:00", held=4, status="confirmed_by_owner")
        self.assertIn(story.OWNER_CONFIRMED, story.booking_note(confirmed))

    def test_accessible_names(self):
        self.assertIn('role="img" aria-label="Illustration: River Rafting"', self.doc)
        self.assertIn('aria-label="Previous page"', self.doc)
        self.assertIn('aria-label="Next page"', self.doc)
        self.assertIn('id="ss-page" aria-live="polite"', self.doc)
        self.assertIn('<div class="bars" aria-hidden="true">', self.doc)
        self.assertIn("setAttribute('inert', '')", self.doc)  # hidden pages are not reachable with Tab

    def test_small_text_contrast(self):
        css = story.STORY_CSS
        self.assertIn(".red{color:#A8442F}", css)  # 5.43 on the story cream; the old red was 3.5
        self.assertGreaterEqual(ui.contrast_ratio("#A8442F", "#FEF4DB"), 4.5)
        self.assertGreaterEqual(ui.contrast_ratio("#FFFFFF", "#A8442F"), 4.5)
        self.assertNotIn("background:#EA4839;color:#fff", self.doc)
        for size in re.findall(r"font:\d+ ([\d.]+)cqw", css):  # small cqw sizes need a max(12px, ...) floor
            if float(size) < 4:
                self.fail(f"font size {size}cqw without a 12px floor")


class Voice(unittest.TestCase):
    def setUp(self):
        self.js = (VOICE_DIR / "call.js").read_text()
        self.css = (VOICE_DIR / "call.css").read_text()

    def test_permission_recording_and_blocked_states(self):
        self.assertIn("Choose Allow", self.js)
        self.assertIn('listening: "Recording"', self.js)
        self.assertIn('aria-pressed', self.js)
        self.assertIn("Microphone access is blocked.", self.js)
        self.assertIn('"Mic blocked"', self.js)
        self.assertIn('.call[data-phase="listening"] .pill-state::before', self.css)

    def test_no_api_key_reaches_the_browser(self):
        front = [p.read_text() for p in VOICE_DIR.iterdir() if p.suffix in (".js", ".html", ".css")]
        front += [ui.CSS, ui.AUTO_SCROLL_JS, story.story_html(plan(), "Raft Rats")]
        for text in front:
            for needle in ("GEMINI_API_KEY", "api_key", "apiKey", "secrets", "AIza"):
                self.assertNotIn(needle, text)
        source = (ROOT / "voice.py").read_text()
        call = source[source.index("value = _call("):source.index(")", source.index("value = _call(") + 200)]
        args = set(re.findall(r"(\w+)=", call))
        self.assertEqual(args, {"key", "default", "you", "bot", "consent", "heard", "ack", "turn_for", "reply", "audio",
                                "notice", "notice_for"})


class Login(unittest.TestCase):
    def app(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(ROOT / "pages" / "login.py"), default_timeout=60)
        at.secrets["OWNER_PASSWORD"] = "test-owner-pass"
        return at.run()

    def test_roles_are_clear(self):
        at = self.app()
        self.assertEqual([h.value for h in at.subheader], ["I'm a customer", "I'm the owner"])
        captions = " ".join(c.value for c in at.caption)
        self.assertIn("Sign in with your mobile number", captions)
        self.assertIn("Sign in with the owner password", captions)

    def test_validation_messages(self):
        at = self.app()
        at.button[0].click().run()
        self.assertEqual(at.error[0].value, "Please enter your mobile number.")
        at.text_input[0].input("12345")
        at.button[0].click().run()
        self.assertIn("valid 10-digit mobile number", at.error[0].value)
        at.text_input[-1].input("")
        at.button[-1].click().run()
        self.assertIn("Please enter the owner password.", [e.value for e in at.error])

    def test_missing_password_setting(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(ROOT / "pages" / "login.py"), default_timeout=60)
        at.secrets["OWNER_PASSWORD"] = ""
        at.run()
        self.assertIn("Owner login isn't set up", at.error[0].value)
        self.assertNotIn("secrets.toml", at.error[0].value)


if __name__ == "__main__":
    unittest.main()
