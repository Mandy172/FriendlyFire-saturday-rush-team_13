"""Three issues from the Streamlit Cloud preview of the polish branch, each reproduced before the fix:
1. StreamlitDuplicateElementKey when a second Squad Story viewer rendered under a later message.
2. An earlier-mentioned 12-year-old applied silently to a stated group of 2 adults ("person 1 is 12").
3. Slot cards shown under a reply that already held places."""
import ast
import unittest
from collections import Counter

from tests import _env
from tests._env import CUSTOMER, chat, history
from tests.test_story_access import BOOK, HELD, PageCase

KID = "can my 12 year old raft"
ADULTS = "Book 2 adults with ages and weights 18 19 and 50 60"
ASK = "Is the 12-year-old coming too?"


def ask(texts, script, tone=None):
    return chat.get_reply_details(history(*texts), client=_env.fake_client(script), customer=CUSTOMER, tone=tone)


def booking_script(tools, **_):
    tools["save_enquiry"](**{**BOOK, "customer_name": "x", "phone": "x"})
    return HELD


# ---------- 1. Squad Story keys ----------

class OneStoryViewer(PageCase):
    script = staticmethod(booking_script)

    def test_story_request_after_open_viewer_has_no_duplicate_key(self):
        at = self.app()
        msg = self.say(at, "rafting saturday 11:00 for 4, ages 20 21 22 23, 60 65 70 75 kg")
        self.assertTrue(msg["plan"])
        at.button(key="story-open-1").click().run()
        self.assertFalse(at.exception)
        at.text_input(key="squad_name-1").set_value("Lake Crew").run()
        # A later message that also has a story plan, typed while the first viewer is open.
        self.say(at, "squad story")
        self.assertFalse(at.exception, [e.value for e in at.exception])
        messages = at.session_state["messages"]
        plans = [i for i, m in enumerate(messages) if m.get("plan")]
        self.assertEqual(len(plans), 2)
        last = len(messages) - 1
        self.assertEqual(at.session_state["story"]["index"], last)
        # Exactly one viewer: the one that was opened (the newest), with its own keys.
        names = [t.key for t in at.text_input if (t.key or "").startswith("squad_name")]
        self.assertEqual(names, [f"squad_name-{last}"])
        self.assertTrue(at.button(key=f"story-shuffle-{last}"))
        self.assertTrue(at.button(key="story-open-1"))  # the older message offers its button again
        at.button(key="story-open-1").click().run()  # reopening the older one moves the viewer, still one
        self.assertFalse(at.exception)
        names = [t.key for t in at.text_input if (t.key or "").startswith("squad_name")]
        self.assertEqual(names, ["squad_name-1"])


class WidgetKeysAudit(unittest.TestCase):
    """Every literal widget key in the pages is unique, and the per-message widgets carry the message index."""

    FILES = ("pages/chat.py", "pages/login.py", "pages/owner.py", "owner_view.py")

    def keys(self, path):
        tree = ast.parse((_env.ROOT / path).read_text())
        literal, formatted = [], []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "key":
                        if isinstance(kw.value, ast.Constant):
                            literal.append(kw.value.value)
                        elif isinstance(kw.value, ast.JoinedStr):
                            formatted.append(ast.unparse(kw.value))
        return literal, formatted

    def test_literal_keys_unique(self):
        for path in self.FILES:
            literal, _ = self.keys(path)
            dupes = [k for k, n in Counter(literal).items() if n > 1]
            self.assertEqual(dupes, [], path)

    def test_story_viewer_keys_have_the_message_index(self):
        tree = ast.parse((_env.ROOT / "pages/chat.py").read_text())
        viewer = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "story_viewer")
        for node in ast.walk(viewer):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg == "key":
                        self.assertIsInstance(kw.value, ast.JoinedStr, ast.unparse(kw.value))
                        self.assertIn("{index}", ast.unparse(kw.value))


# ---------- 2. an earlier age and an explicit group ----------

class ComingToo(unittest.TestCase):
    def setUp(self):
        _env.reset_db()
        self.calls = []

    def script(self, reply):
        def run(**kw):
            self.calls.append(kw)
            return reply
        return run

    def test_parses_ages_and_weights_together(self):
        self.assertEqual(chat.facts_from_message(ADULTS), ([18, 19], [50.0, 60.0], 2))
        self.assertEqual(chat.facts_from_message("2 people, ages and weights: 20, 21, 55 kg, 65 kg"),
                         ([20, 21], [55.0, 65.0], 2))

    def test_explicit_group_with_matching_count_is_used(self):
        self.assertEqual(chat.chat_facts(["rafting saturday", ADULTS]), ([18, 19], [50.0, 60.0], 2))
        out = ask(["rafting saturday", ADULTS], self.script("Yes, both of you can raft."))
        self.assertEqual(out["reply"], "Yes, both of you can raft.")
        self.assertNotIn("12", out["reply"])

    def test_earlier_age_not_in_group_asks_first_without_the_model(self):
        out = ask([KID, ADULTS], self.script("No. person 1 is 12."))
        self.assertIn(ASK, out["reply"])
        self.assertNotIn("person 1 is 12", out["reply"])
        self.assertEqual(self.calls, [])  # asked in code: no model call, so nothing can be held
        self.assertFalse(out["plan"])
        self.assertFalse(out["slots"])
        self.assertIsNone(out["punchline"])

    def test_no_the_child_is_not_coming_uses_the_two_adults(self):
        texts = [KID, ADULTS, "no, just the two of us"]
        self.assertEqual(chat.chat_facts(texts), ([18, 19], [50.0, 60.0], 2))
        out = ask(texts, self.script("Yes, both of you can raft."))
        self.assertEqual(out["reply"], "Yes, both of you can raft.")
        self.assertEqual(len(self.calls), 1)

    def test_yes_the_child_is_coming_still_no(self):
        for answer in ("yes", "yes he is coming", "haan", "she's coming too"):
            with self.subTest(answer):
                self.calls.clear()
                texts = [KID, ADULTS, answer]
                ages, _, size = chat.chat_facts(texts)
                self.assertEqual((sorted(ages), size), ([12, 18, 19], 3))
                out = ask(texts, self.script("Sure, all 3 of you are good to go!"))
                self.assertTrue(out["reply"].startswith("No."), out["reply"])
                self.assertIn("minimum age of 14", out["reply"])
                self.assertEqual(self.calls, [])  # the No is decided in code: the model cannot hold places
                self.assertEqual(chat.guard_reply("Sure, all 3 can raft!", chat.TurnLog(), texts)[1], "not allowed")

    def test_unclear_answer_asks_again(self):
        out = ask([KID, ADULTS, "what time does it start?"], self.script("At 11:00."))
        self.assertIn(ASK, out["reply"])
        self.assertEqual(self.calls, [])

    def test_group_change_between_adults_does_not_ask(self):
        out = ask(["rafting for 4, ages 20 21 22 23, 60 kg each", "make it 2 people, ages 20 21, 60 kg each"],
                  self.script("Yes, both of you can raft."))
        self.assertEqual(out["reply"], "Yes, both of you can raft.")

    def test_kid_in_the_stated_group_still_no(self):
        out = ask([KID, "book 2 people, ages 12 and 40, 40 kg and 70 kg"], self.script("Sure, you can both raft!"))
        self.assertTrue(out["reply"].startswith("No."), out["reply"])
        self.assertNotIn(ASK, out["reply"])


# ---------- 3. no slot cards after a hold ----------

class NoSlotCardsAfterHold(unittest.TestCase):
    def setUp(self):
        _env.reset_db()
        self.saved = (chat.TONE_MODE, chat.SQUAD_STORY)
        chat.TONE_MODE = chat.SQUAD_STORY = True

    def tearDown(self):
        chat.TONE_MODE, chat.SQUAD_STORY = self.saved

    def test_slot_lookup_then_hold_shows_no_slot_cards(self):
        def script(tools, **_):
            tools["check_slots"](activity_id="rafting", date="2026-12-12")
            tools["save_enquiry"](**{**BOOK, "customer_name": "x", "phone": "x"})
            return HELD
        out = ask(["rafting saturday 11:00 for 4, ages 20 21 22 23, 60 65 70 75 kg"], script, tone={"mode": "plain"})
        self.assertEqual(out["slots"], [])
        self.assertEqual(out["plan"]["held"], 4)  # the booking card is shown instead

    def test_slot_lookup_without_hold_still_shows_cards(self):
        def script(tools, **_):
            tools["check_slots"](activity_id="rafting", date="2026-12-12")
            return "Rafting has slots at 07:00 and 11:00."
        out = ask(["rafting on 12 dec?"], script, tone={"mode": "plain"})
        self.assertTrue(out["slots"])


if __name__ == "__main__":
    unittest.main()
