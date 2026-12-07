"""Tone dial, humour gate, plain mode and meme cards (mocked model)."""
import unittest

import squad_story as story
import tone
from tests import _env
from tests._env import CUSTOMER, chat, history

FUN = {"mode": "fun", "level": 2, "reason": "test"}
PLAIN = {"mode": "plain", "level": 0, "reason": "test"}


class ReadTone(unittest.TestCase):
    def test_formal_price_question_stays_plain(self):
        t = tone.read_tone(["Could you please tell me the price of river rafting for two adults?"], "auto", None)
        self.assertEqual((t["mode"], t["level"]), ("plain", 0))

    def test_bro_broke_lol_is_fun(self):
        t = tone.read_tone(["bro im broke lol"], "auto", None)
        self.assertEqual(t["mode"], "fun")
        self.assertEqual(t["level"], 2)  # broke is a meme situation

    def test_just_tell_me_locks_plain_after_playful(self):
        msgs = ["bro im broke lol", "haha yaar kayak kitna hai 😂", "just tell me the price"]
        self.assertEqual(tone.read_tone(msgs[:2], "auto", None)["mode"], "fun")
        self.assertEqual(tone.read_tone(msgs, "auto", None)["mode"], "plain")
        later = msgs + ["lol ok bro 😂😂 haha!!"]
        self.assertEqual(tone.read_tone(later, "auto", None)["mode"], "plain")  # locked for the rest of the chat

    def test_neutral_first_message_is_plain(self):
        for text in ("hi", "what activities do you have", "hello!"):
            self.assertEqual(tone.read_tone([text], "auto", None)["mode"], "plain", text)

    def test_one_signal_first_then_two_across_chat(self):
        self.assertEqual(tone.read_tone(["hey lol"], "auto", None)["mode"], "plain")
        self.assertEqual(tone.read_tone(["hey lol", "what's there haha"], "auto", None)["mode"], "fun")

    def test_toggle_beats_signals(self):
        self.assertEqual(tone.read_tone(["bro im broke lol 😂"], "plain", None)["mode"], "plain")
        self.assertEqual(tone.read_tone(["Kindly share the price, sir."], "fun", None)["mode"], "fun")
        self.assertEqual(tone.read_tone(["just tell me the price"], "fun", "plain")["mode"], "fun")

    def test_saved_pref_only_with_auto(self):
        self.assertEqual(tone.read_tone(["hi"], "auto", "fun")["mode"], "fun")
        self.assertEqual(tone.read_tone(["hi"], "plain", "fun")["mode"], "plain")
        self.assertEqual(tone.read_tone(["bro lol haha"], "auto", "plain")["mode"], "plain")
        self.assertEqual(tone.read_tone(["bro lol haha"], "fun", "plain")["mode"], "fun")

    def test_level_1_without_meme_situation(self):
        t = tone.read_tone(["haha lol first time here!!"], "auto", None)
        self.assertEqual((t["mode"], t["level"]), ("fun", 1))

    def test_result_shape(self):
        t = tone.read_tone([], "auto", None)
        self.assertEqual(set(t), {"mode", "level", "reason"})

    def test_hinglish_mirroring_only_when_customer_writes_it(self):
        self.assertTrue(tone.writes_hinglish(["yaar kitna paisa lagega"]))
        self.assertFalse(tone.writes_hinglish(["how much does it cost"]))
        en = tone.pick_punchline("broke", hinglish=False, seed=0)
        self.assertIn(en, tone.load_jokes()["situations"]["broke"]["en"])

    def test_jokes_file_shape(self):
        jokes = tone.load_jokes()["situations"]
        for name in ("broke", "nervous", "big_group", "indecisive", "first_timer", "celebrating"):
            self.assertTrue(5 <= len(jokes[name]["en"]) <= 8, name)


GATE_CASES = {
    "rules failure": ("bro lol my 12 year old wants to raft haha", lambda **_: "Sure, rafting is fun!"),
    "medical": ("bro lol haha i have asthma can i kayak", lambda **_: "The owner will check that."),
    "pregnancy": ("lol bro im pregnant haha can i kayak", lambda **_: "The owner will check that."),
    "weather": ("bro lol will it rain on saturday haha", lambda **_: "I can't promise anything about that."),
    "refund": ("bro lol i want my money back haha", lambda **_: "I can pass that on."),
    "cancel": ("lol bro cancel my booking haha", lambda **_: "I can pass that on."),
    "complaint": ("bro lol your staff was rude haha", lambda **_: "Sorry to hear that."),
    "owner-bound": ("bro lol can you ask the owner something haha",
                    lambda tools, **_: (tools["request_owner_action"](name="x", phone="x", kind="question",
                                                                      summary="a question"), "Passed on.")[1]),
    "error": ("bro im broke lol", lambda **_: ValueError("boom")),
    "busy": ("bro im broke lol", lambda **_: _env.ApiError(503, "UNAVAILABLE")),
}


class HumourGate(unittest.TestCase):
    def setUp(self):
        _env.reset_db()

    def test_gate_off_in_every_tone(self):
        for name, (text, script) in GATE_CASES.items():
            for toggle in ("auto", "plain", "fun"):
                with self.subTest(case=name, toggle=toggle):
                    _env.reset_db()
                    t = tone.read_tone([text], toggle, None)
                    d = chat.get_reply_details(history(text), client=_env.fake_client(script),
                                               sleep=lambda s: None, customer=CUSTOMER, tone=t)
                    self.assertIsNone(d["punchline"])
                    self.assertIsNone(d["meme_situation"])
                    self.assertFalse(d["humour_allowed"])
                    self.assertIsNone(d["plan"])

    def test_pure_gate(self):
        self.assertFalse(tone.humour_gate("price?", "ok", rules_no=True)[0])
        self.assertFalse(tone.humour_gate("price?", "ok", owner_bound=True)[0])
        self.assertFalse(tone.humour_gate("price?", chat.BUSY_MESSAGE, is_error=True)[0])
        self.assertFalse(tone.humour_gate("is the river safe", "ok")[0])
        self.assertTrue(tone.humour_gate("kayak price lol", "Rs 500 per person.")[0])

    def test_fun_open_gate_adds_one_line_and_one_meme(self):
        d = chat.get_reply_details(history("bro im broke lol, kayak price?"),
                                   client=_env.reply_with("Lake Kayaking is Rs 500 per person."),
                                   customer=CUSTOMER, tone=tone.read_tone(["bro im broke lol, kayak price?"]))
        self.assertTrue(d["punchline"])
        self.assertEqual(d["meme_situation"], "broke")  # a single situation: at most one card


class PlainMode(unittest.TestCase):
    def setUp(self):
        _env.reset_db()

    def test_plain_has_no_punchline_or_meme(self):
        for text in ("bro im broke lol, kayak price?", "What is the price of kayaking?"):
            d = chat.get_reply_details(history(text), client=_env.reply_with("Lake Kayaking is Rs 500 per person."),
                                       customer=CUSTOMER, tone=tone.read_tone([text], "plain", None))
            self.assertIsNone(d["punchline"])
            self.assertIsNone(d["meme_situation"])
        self.assertEqual(tone.decorations(PLAIN, True, "broke"), {"punchline": None, "meme": False})

    def test_plain_prompt_leads_with_answer(self):
        prompt = chat.build_system_prompt(chat.DATA, None, PLAIN)
        self.assertIn("direct answer in the first line", prompt)
        self.assertIn("no jokes", prompt)

    def test_tone_never_removes_rules(self):
        base = chat.build_system_prompt(chat.DATA, None)
        for t in (PLAIN, FUN):
            prompt = chat.build_system_prompt(chat.DATA, None, t)
            for line in base.splitlines():
                self.assertIn(line, prompt)


class MemeCard(unittest.TestCase):
    def test_renders_each_template(self):
        from io import BytesIO

        from PIL import Image
        for situation in tone.MEME_SITUATIONS:
            png = story.render_meme_card(situation)
            img = Image.open(BytesIO(png))
            self.assertEqual(img.size, story.MEME_SIZE)
            self.assertEqual(img.getpixel((0, 0))[:3], (0x13, 0x13, 0x13))  # border
            self.assertEqual(img.getpixel((300, 40))[:3], (0xFE, 0xF4, 0xDB))  # cream background

    def test_no_card_outside_level_2(self):
        self.assertFalse(tone.decorations({"mode": "fun", "level": 1}, True, "broke")["meme"])
        self.assertFalse(tone.decorations(FUN, True, "celebrating")["meme"])
        self.assertTrue(tone.decorations(FUN, True, "broke")["meme"])
        self.assertIsNone(story.render_meme_card("celebrating"))


if __name__ == "__main__":
    unittest.main()
