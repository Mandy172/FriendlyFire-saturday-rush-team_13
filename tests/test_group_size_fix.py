"""Live issue: "we're 5 friends, all around 20" was sent to the owner as a group of 10 or more (the model passed the
age 20 as group_size). Groups of 10+ still go to the owner; 9 or fewer do not. Also: no joke or meme card twice in a
chat. Mocked model only."""
import unittest

import tone
from tests import _env
from tests._env import CUSTOMER, PHONE, chat, db, history

FIVE = "we're 5 friends, all around 20, want to do rafting and camping together"


def model_reads_age_as_size(group_size=20, ages=(20,)):
    """A model that passes the age as group_size, then copies the verdict texts (as the prompt tells it to)."""
    def script(tools, **_):
        results = [tools["check_rules"](activity_id=a, ages=list(ages), group_size=group_size)
                   for a in ("rafting", "camping")]
        script.results = results
        return " ".join(r["verdict_text"] for r in results)
    return script


class GroupSize(unittest.TestCase):
    def setUp(self):
        _env.reset_db()

    def ask(self, texts, script):
        return chat.get_reply(history(*texts), client=_env.fake_client(script), customer=CUSTOMER)

    def test_five_friends_around_20_not_sent_to_owner(self):
        script = model_reads_age_as_size()
        reply = self.ask([FIVE], script)
        self.assertNotIn("10 or more", reply)
        self.assertNotIn("owner", reply.lower())
        self.assertIn("Before I can say yes", reply)
        self.assertIn("each person's age", reply)
        self.assertIn("each person's weight", reply)
        self.assertEqual([r["group_size"] for r in script.results], [5, 5])
        self.assertNotIn("owner", [r["verdict"] for r in script.results])

    def test_follow_up_book_directly_gives_same_answer(self):
        first = self.ask([FIVE], model_reads_age_as_size())
        msgs = history(FIVE) + [{"role": "assistant", "content": first},
                                {"role": "user", "content": "can't I just book directly?"}]
        second = chat.get_reply(msgs, client=_env.fake_client(model_reads_age_as_size()), customer=CUSTOMER)
        self.assertEqual(second, first)

    def test_follow_up_save_with_age_as_size_is_not_an_owner_case(self):
        def script(tools, **_):
            script.r = tools["save_enquiry"](customer_name="x", phone="x", activity="rafting", date="2026-12-12",
                                             time="11:00", group_size=20, summary="s", promised="p",
                                             needs_owner=False, ages=[20], weights_kg=[])
            return "Please send each person's age and weight."
        self.ask([FIVE, "can't I just book directly?"], script)
        self.assertEqual((script.r["saved"], script.r["reason"]), (False, "missing_info"))
        self.assertEqual(db.list_enquiries(), [])

    def test_group_of_nine_not_owner(self):
        script = model_reads_age_as_size()
        reply = self.ask(["we're 9 friends, all around 20, rafting and camping"], script)
        self.assertNotIn("10 or more", reply)
        self.assertEqual([r["group_size"] for r in script.results], [9, 9])
        full = chat.check_rules("rafting", [20] * 9, 9, [60] * 9)
        self.assertEqual(full["verdict"], "yes")
        r = chat.save_enquiry(customer_name="A", phone=PHONE, activity="rafting", date="2026-12-13", time="10:00",
                              group_size=9, summary="s", promised="p", needs_owner=False, ages=[20] * 9,
                              weights_kg=[60] * 9)
        self.assertEqual((r["status"], r["hold"]), ("confirmed_by_data", 9))

    def test_group_of_ten_still_goes_to_owner(self):
        script = model_reads_age_as_size()
        reply = self.ask(["we're 10 friends, all around 20, rafting and camping"], script)
        self.assertEqual([r["group_size"] for r in script.results], [10, 10])
        self.assertEqual(script.results[1]["verdict"], "owner")  # camping: no limits, only the group rule
        self.assertIn("10 or more", reply)
        self.assertEqual(chat.check_rules("rafting", [20] * 10, 10, [60] * 10)["verdict"], "owner")
        r = chat.save_enquiry(customer_name="A", phone=PHONE, activity="rafting", date="2026-12-13", time="10:00",
                              group_size=10, summary="s", promised="p", needs_owner=False, ages=[20] * 10,
                              weights_kg=[60] * 10)
        self.assertEqual((r["status"], r["hold"]), ("needs_owner", 0))

    def test_real_group_size_never_changed(self):
        for texts, size in ((["we are 12 people, my son is 12", "rafting?"], 12),
                            (["we're 5, and 7 more friends are joining, 12 total, all adults"], 12),
                            (["group of 15 for camping, everyone around 20"], 15)):
            with self.subTest(texts):
                def script(tools, size=size, **_):
                    script.r = tools["check_rules"](activity_id="camping", ages=[], group_size=size)
                    return script.r["verdict_text"]
                self.ask(texts, script)
                self.assertEqual((script.r["group_size"], script.r["verdict"]), (size, "owner"))


class NoRepeats(unittest.TestCase):
    def test_punchlines_rotate_and_never_repeat(self):
        jokes = tone.load_jokes()["situations"]
        total = len(jokes["broke"]["en"]) + len(jokes["general"]["en"])
        used = []
        for seed in range(total + 3):
            line = tone.pick_punchline("broke", seed=seed, used=used)
            if line is None:
                break
            self.assertNotIn(line, used)
            used.append(line)
        self.assertEqual(len(used), len(set(jokes["broke"]["en"]) | set(jokes["general"]["en"])))
        self.assertIsNone(tone.pick_punchline("broke", seed=0, used=used))

    def test_meme_card_once_per_situation(self):
        fun = {"mode": "fun", "level": 2}
        self.assertTrue(tone.decorations(fun, True, "broke")["meme"])
        self.assertFalse(tone.decorations(fun, True, "broke", used_memes=["broke"])["meme"])
        self.assertTrue(tone.decorations(fun, True, "nervous", used_memes=["broke"])["meme"])

    def test_chat_page_never_repeats(self):
        _env.reset_db()
        db.upsert_customer(PHONE, CUSTOMER["name"], "", "", None, "")
        saved = (chat.TONE_MODE, chat.SQUAD_STORY, chat.get_reply_details)
        chat.TONE_MODE = chat.SQUAD_STORY = True
        real = saved[2]
        chat.get_reply_details = lambda m, customer=None, tone=None, **_: real(
            m, client=_env.reply_with("Lake Kayaking is Rs 500 per person 😄"), customer=customer, tone=tone)
        try:
            from streamlit.testing.v1 import AppTest
            at = AppTest.from_file(str(_env.ROOT / "pages" / "chat.py"), default_timeout=60)
            at.session_state["role"], at.session_state["phone"] = "customer", PHONE
            at.session_state["name"], at.session_state["returning"] = CUSTOMER["name"], False
            at.session_state["tone_toggle"] = "Make it fun"
            at.run()
            for _ in range(6):
                at.chat_input[0].set_value("bro im broke lol 😂 kayak price?").run()
                self.assertFalse(at.exception)
            replies = [m for m in at.session_state["messages"] if m["role"] == "assistant"]
            lines = [m["punchline"] for m in replies if m.get("punchline")]
            memes = [m["meme"] for m in replies if m.get("meme")]
            self.assertGreater(len(lines), 1)
            self.assertEqual(len(lines), len(set(lines)))
            self.assertEqual(memes, ["broke"])
        finally:
            chat.TONE_MODE, chat.SQUAD_STORY, chat.get_reply_details = saved


if __name__ == "__main__":
    unittest.main()
