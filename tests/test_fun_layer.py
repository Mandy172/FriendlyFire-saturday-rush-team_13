"""Fun layer: quick-reply chips (same path as typing), the "Which squad are you?" quiz (code only), the humour gate
on both, Hinglish approval words caught by the reply guard, and check_rules / save_enquiry left untouched."""
import inspect
import re
import unittest

import tone
from tests import _env
from tests._env import CUSTOMER, PHONE, chat, db, history, reply_with
from tests.test_flags_off import load_head_chat_logic
from tests.test_story_access import db_dump


class Page(unittest.TestCase):
    reply = "Lake Kayaking is Rs 500 per person."

    def setUp(self):
        _env.reset_db()
        db.upsert_customer(PHONE, CUSTOMER["name"], "", "", None, "")
        self.saved = (chat.TONE_MODE, chat.SQUAD_STORY, chat.get_reply_details, chat.check_rules)
        chat.TONE_MODE = chat.SQUAD_STORY = True
        self.calls, self.rule_calls = [], []
        real, real_rules = self.saved[2], self.saved[3]
        chat.check_rules = lambda *a, **k: (self.rule_calls.append(a), real_rules(*a, **k))[1]

        def fake(messages, customer=None, tone=None, **_):
            def script(**kw):
                self.calls.append([p.text for c in kw["contents"] for p in c.parts])
                return self.reply
            return real(messages, client=_env.fake_client(script), customer=customer, tone=tone)
        chat.get_reply_details = fake

    def tearDown(self):
        chat.TONE_MODE, chat.SQUAD_STORY, chat.get_reply_details, chat.check_rules = self.saved

    def app(self, toggle=None):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(_env.ROOT / "pages" / "chat.py"), default_timeout=60)
        at.session_state["role"], at.session_state["phone"] = "customer", PHONE
        at.session_state["name"], at.session_state["returning"] = CUSTOMER["name"], False
        if toggle:
            at.session_state["tone_toggle"] = toggle
        at.run()
        self.assertFalse(at.exception)
        return at

    def keys(self, at):
        return {b.key for b in at.button}

    def chip(self, at, label):
        return next(b for b in at.button if (b.key or "").startswith("chip-") and b.label == label)


class Chips(Page):
    def test_chips_on_new_chat_and_after_each_reply(self):
        at = self.app()
        self.assertTrue({"chip-0", "chip-1", "chip-2", "chip-3", "chip-quiz"} <= self.keys(at))
        at.chat_input[0].set_value("kayak price?").run()
        self.assertTrue({"chip-0", "chip-1", "chip-2", "chip-3", "chip-quiz"} <= self.keys(at))

    def test_chip_uses_same_path_as_typing(self):
        for label, message in tone.CHIPS + tone.FUN_CHIPS:
            with self.subTest(label):
                _env.reset_db()
                self.calls.clear()
                typed = self.app()
                typed.chat_input[0].set_value(message).run()
                typed_calls, typed_messages = list(self.calls), typed.session_state["messages"]
                self.calls.clear()
                clicked = self.app()
                self.chip(clicked, label).click().run()
                self.assertFalse(clicked.exception)
                self.assertEqual(self.calls, typed_calls)
                self.assertEqual(self.calls, [[message]])
                self.assertEqual(clicked.session_state["messages"], typed_messages)

    def test_guard_still_applies_to_chip_messages(self):
        self.reply = "Haan bilkul, your 12-year-old can raft! 🔥"
        at = self.app()
        at.chat_input[0].set_value("my son is 12").run()
        self.chip(at, "Plan for my group").click().run()
        self.assertNotIn("can raft", at.session_state["messages"][-1]["content"])


class HumourGateOnChipsAndQuiz(Page):
    def test_chips_hidden_on_gated_topics(self):
        for text in ("I want a refund", "i have asthma, can i kayak?", "is it safe if it rains?",
                     "how do I pay, can I pay by card?"):
            with self.subTest(text):
                at = self.app()
                at.button(key="chip-quiz").click().run()
                self.assertIn("quiz-0-0", self.keys(at))
                at.chat_input[0].set_value(text).run()
                keys = self.keys(at)
                self.assertNotIn("chip-quiz", keys)
                self.assertNotIn("chip-3", keys)  # Surprise me
                self.assertFalse(any(k.startswith("quiz-") for k in keys))  # an open quiz is closed
                self.assertFalse(any(k.startswith("chip-") for k in keys))  # no chips at all on serious topics

    def test_fun_chips_hidden_in_straight_answers(self):
        keys = self.keys(self.app(toggle="Straight answers"))
        self.assertNotIn("chip-quiz", keys)
        self.assertNotIn("chip-3", keys)
        self.assertIn("chip-2", keys)


class Quiz(Page):
    def run_quiz(self, at, answers=(0, 0, 1, 1)):
        at.button(key="chip-quiz").click().run()
        for step, pick in enumerate(answers):
            at.button(key=f"quiz-{step}-{pick}").click().run()
            self.assertFalse(at.exception)
        return at

    def test_quiz_needs_no_model_call_no_rules_no_writes(self):
        at = self.app()
        before = db_dump()
        self.run_quiz(at)
        text = " ".join(m.value for m in at.markdown)
        self.assertIn("The Rapid Riders", text)
        self.assertIn("River Rafting", text)
        self.assertIn("Rs 900 per person", text)
        self.assertTrue(any(tone.QUIZ_LABEL in c.value for c in at.caption))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.rule_calls, [])
        self.assertEqual(db_dump(), before)
        self.assertEqual(at.session_state["messages"], [])

    def test_plan_it_sends_through_normal_chat(self):
        at = self.run_quiz(self.app())
        at.button(key="quiz-plan").click().run()
        self.assertEqual(self.calls, [["Plan it for us: River Rafting"]])
        self.assertEqual(at.session_state["messages"][0], {"role": "user", "content": "Plan it for us: River Rafting"})
        self.assertNotIn("quiz", at.session_state)

    def test_results_only_suggest_activities_in_data(self):
        ids = {a["id"] for a in chat.DATA["activities"]}
        import itertools
        for answers in itertools.product(range(3), repeat=4):
            r = tone.quiz_result(answers, chat.DATA)
            self.assertIn(r["activity_id"], ids)
            a = next(a for a in chat.DATA["activities"] if a["id"] == r["activity_id"])
            self.assertEqual((r["activity_name"], r["price"]), (a["name"], a["price_per_person_inr"]))


class HinglishGuard(unittest.TestCase):
    def setUp(self):
        _env.reset_db()

    def reply(self, texts, model_reply):
        return chat.get_reply(history(*texts), client=reply_with(model_reply), customer=CUSTOMER)

    def test_hinglish_yes_for_12_year_old_is_rewritten(self):
        for yes in ("Haan, rafting kar sakta hai!", "Ha ji, chalo!", "Bilkul! 🔥", "Pakka, ho jayega",
                    "Done! Rafting it is", "Ho jayega bro", "Chalega 😎", "Mast, let's go", "Sure yaar"):
            with self.subTest(yes):
                out = self.reply(["mera beta 12 saal ka hai, my son is 12", "rafting kar sakta hai?"], yes)
                self.assertTrue(out.startswith("No."), out)

    def test_hinglish_yes_with_missing_info_is_rewritten(self):
        for yes in ("Haan bilkul!", "Pakka ho jayega 🔥", "Chalega, sab kar sakte ho"):
            with self.subTest(yes):
                out = self.reply(["we are 3 for rafting, age 20"], yes)
                self.assertIn("Before I can say yes", out)

    def test_hinglish_claim_without_any_check_is_rewritten(self):
        out = self.reply(["my kid wants to kayak"], "Your kid bilkul kar sakta hai kayaking!")
        self.assertIn("Before I can say yes", out)

    def test_hinglish_price_reply_is_left_alone(self):
        self.assertEqual(self.reply(["kayak ka price kya hai?"], "Kayaking Rs 500 per person hai."),
                         "Kayaking Rs 500 per person hai.")

    def test_guard_only_stricter(self):
        for word in ("yes", "yeah", "yep", "yup", "sure", "absolutely", "of course", "definitely", "certainly",
                     "great news", "good news"):
            self.assertTrue(chat.APPROVAL_START_RE.match(word))


class ToneText(unittest.TestCase):
    def test_prompts(self):
        plain = tone.prompt_section({"mode": "plain", "hinglish": True})
        self.assertIn("no jokes, punchlines, emoji or banter", plain)
        self.assertNotIn("Hinglish", plain)
        fun = tone.prompt_section({"mode": "fun", "level": 1})
        self.assertIn("first-timers are welcome", fun)
        self.assertIn("Never invent equipment", fun)
        self.assertIn("Reply in English.", fun)
        self.assertNotIn("Hinglish", fun)
        hinglish = tone.prompt_section({"mode": "fun", "level": 1, "hinglish": True})
        self.assertIn("light Hinglish", hinglish)
        self.assertIn("stays in plain English, copied from verdict_text", hinglish)


class Untouched(unittest.TestCase):
    def test_check_rules_and_save_enquiry_unchanged(self):
        head = load_head_chat_logic()
        if head is None:
            self.skipTest("git HEAD version not available")
        for name in ("check_rules", "save_enquiry", "_evaluate_rules"):
            self.assertEqual(inspect.getsource(getattr(chat, name)), inspect.getsource(getattr(head, name)), name)

    def test_flags_off_no_chips_or_quiz(self):
        saved = (chat.TONE_MODE, chat.SQUAD_STORY)
        chat.TONE_MODE = chat.SQUAD_STORY = False
        try:
            from streamlit.testing.v1 import AppTest
            at = AppTest.from_file(str(_env.ROOT / "pages" / "chat.py"), default_timeout=60)
            at.session_state["role"], at.session_state["phone"] = "customer", PHONE
            at.session_state["name"], at.session_state["returning"] = CUSTOMER["name"], False
            at.run()
            keys = {b.key for b in at.button}
            self.assertFalse(any(re.match(r"(chip|quiz)", k or "") for k in keys))
            self.assertIn("suggest-0", keys)
        finally:
            chat.TONE_MODE, chat.SQUAD_STORY = saved


if __name__ == "__main__":
    unittest.main()
