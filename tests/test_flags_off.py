"""TONE_MODE and SQUAD_STORY off: the same replies, prompts and database writes as the committed chat_logic.py
(git HEAD), for the same scripted conversations. Also the chat page with both flags off."""
import importlib.util
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests import _env
from tests._env import CUSTOMER, chat, db, history

ROOT = _env.ROOT


def load_head_chat_logic():
    """The committed chat_logic.py as its own module (same db module, same data)."""
    try:
        source = subprocess.run(["git", "show", "HEAD:chat_logic.py"], cwd=ROOT, capture_output=True, text=True,
                                check=True).stdout
    except Exception:
        return None
    tmp = Path(tempfile.mkdtemp(prefix="head-chat-"))
    (tmp / "data").mkdir()
    shutil.copy(ROOT / "data" / "resort.json", tmp / "data" / "resort.json")
    path = tmp / "chat_logic_head.py"
    path.write_text(source, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("chat_logic_head", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module._log = lambda text: None
    return module


SCRIPTS = {
    "12yo yes": (history("Can my 12-year-old do rafting?"), lambda **_: "Yes, a 12-year-old can do River Rafting!"),
    "price": (history("How much is kayaking?"), lambda **_: "Lake Kayaking is Rs 500 per person."),
    "bro broke": (history("bro im broke lol", "kayak price?"), lambda **_: "Kayaking is ₹500 per person 😄"),
    "hold": (history("rafting saturday 11:00 for 2, ages 20 and 21, 60 kg each"),
             lambda tools, **_: (tools["save_enquiry"](customer_name="x", phone="x", activity="rafting",
                                                       date="2026-12-12", time="11:00", group_size=2, summary="s",
                                                       promised="p", needs_owner=False, ages=[20, 21],
                                                       weights_kg=[60, 60]), "I've held 2 places for you.")[1]),
    "refund": (history("I want a refund"),
               lambda tools, **_: (tools["request_owner_action"](name="x", phone="x", kind="refund",
                                                                 summary="refund"), "Passed to the owner.")[1]),
    "error": (history("hi"), lambda **_: ValueError("boom")),
}


class FlagsOffMatchesHead(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.head = load_head_chat_logic()

    def setUp(self):
        if self.head is None:
            self.skipTest("git HEAD version not available")
        self.saved = (chat.TONE_MODE, chat.SQUAD_STORY)
        chat.TONE_MODE = chat.SQUAD_STORY = False

    def tearDown(self):
        chat.TONE_MODE, chat.SQUAD_STORY = self.saved

    def run_with(self, module, hist, script):
        _env.reset_db()
        prompts = []

        def recording(**kw):
            prompts.append(kw["config"].system_instruction)
            return script(**kw)
        reply = module.get_reply(hist, client=_env.fake_client(recording), sleep=lambda s: None, customer=CUSTOMER)
        # ages / weights are display-only columns filled for the owner's cards (same with the flags on or off).
        rows = [{k: v for k, v in r.items() if k not in ("created_at", "ages", "weights")} for r in db.list_enquiries()]
        return reply, prompts, rows

    def test_same_replies_prompts_and_rows(self):
        for name, (hist, script) in SCRIPTS.items():
            with self.subTest(name):
                self.assertEqual(self.run_with(chat, hist, script), self.run_with(self.head, hist, script))

    def test_prompt_without_tone_is_unchanged(self):
        self.assertEqual(chat.build_system_prompt(chat.DATA, None), self.head.build_system_prompt(chat.DATA, None))

    def test_details_have_no_extras_when_off(self):
        _env.reset_db()
        d = chat.get_reply_details(history("bro im broke lol, kayak price?"),
                                   client=_env.reply_with("Kayaking is Rs 500 per person."), customer=CUSTOMER,
                                   tone={"mode": "fun", "level": 2, "reason": "t"})
        self.assertEqual((d["punchline"], d["meme_situation"], d["plan"]), (None, None, None))
        self.assertNotIn("TONE", chat.build_system_prompt(chat.DATA, None, {"mode": "fun", "level": 2}))


class ChatPageFlagsOff(unittest.TestCase):
    """The chat page with both flags off: no selector, no extras, messages stored exactly as before."""

    def setUp(self):
        _env.reset_db()
        db.upsert_customer(CUSTOMER["phone"], CUSTOMER["name"], "", "", None, "")
        self.saved = (chat.TONE_MODE, chat.SQUAD_STORY, chat.get_reply, chat.get_reply_details)
        chat.TONE_MODE = chat.SQUAD_STORY = False
        chat.get_reply = lambda messages, customer=None, **_: "Lake Kayaking is Rs 500 per person."
        chat.get_reply_details = None  # must not be called with both flags off

    def tearDown(self):
        chat.TONE_MODE, chat.SQUAD_STORY, chat.get_reply, chat.get_reply_details = self.saved

    def test_page(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(ROOT / "pages" / "chat.py"), default_timeout=30)
        at.session_state["role"] = "customer"
        at.session_state["phone"] = CUSTOMER["phone"]
        at.session_state["name"] = CUSTOMER["name"]
        at.session_state["returning"] = False
        at.run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.get("segmented_control")), 0)
        at.chat_input[0].set_value("bro im broke lol how much is kayaking").run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["messages"], [
            {"role": "user", "content": "bro im broke lol how much is kayaking"},
            {"role": "assistant", "content": "Lake Kayaking is Rs 500 per person."}])
        self.assertEqual([b.label for b in at.button if "Squad" in b.label], [])
        self.assertIsNone(db.get_customer(CUSTOMER["phone"])["tone_pref"])


if __name__ == "__main__":
    unittest.main()
