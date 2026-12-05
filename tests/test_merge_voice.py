"""After merging main (voice) into fun: spoken turns go through the same tone, humour gate and Squad Story flow,
and the voice reply is still delivered when the tone selector reruns. Mocked model; no audio or network."""
import unittest

from tests import _env
from tests._env import CUSTOMER, PHONE, chat, db
import voice


def voice_state(prompt, rec_id="rec-1"):
    """The panel state right after listen() transcribed a recording (step 1 in voice.py)."""
    return {"last_id": rec_id, "heard": prompt, "prompt": prompt, "awaiting": rec_id, "turn_for": "", "reply": "",
            "audio": "", "notice": "", "notice_for": ""}


class SpokenTurns(unittest.TestCase):
    REPLY = "Lake Kayaking is Rs 500 per person."

    def setUp(self):
        _env.reset_db()
        db.upsert_customer(PHONE, CUSTOMER["name"], "", "", None, "")
        self.saved = (chat.TONE_MODE, chat.SQUAD_STORY, chat.get_reply_details, voice.say)
        chat.TONE_MODE = chat.SQUAD_STORY = True
        real = chat.get_reply_details
        reply = self.REPLY

        def fake(messages, customer=None, tone=None, **_):
            return real(messages, client=_env.reply_with(reply), customer=customer, tone=tone)
        chat.get_reply_details = fake
        self.spoken = []
        real_say = self.saved[3]

        def recording_say(text):
            self.spoken.append(text)
            return real_say(text)
        voice.say = recording_say

    def tearDown(self):
        chat.TONE_MODE, chat.SQUAD_STORY, chat.get_reply_details, voice.say = self.saved

    def app(self, prompt, toggle=None):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(_env.ROOT / "pages" / "chat.py"), default_timeout=60)
        at.session_state["role"], at.session_state["phone"] = "customer", PHONE
        at.session_state["name"], at.session_state["returning"] = CUSTOMER["name"], False
        at.session_state["voice_call_state"] = voice_state(prompt)
        if toggle:
            at.session_state["tone_toggle"] = toggle
        at.run()
        self.assertFalse(at.exception)
        return at

    def test_spoken_turn_keeps_extras_and_speaks_only_the_reply(self):
        at = self.app("bro im broke lol kayak price for 3 people")
        messages = at.session_state["messages"]
        self.assertEqual(messages[0], {"role": "user", "content": "bro im broke lol kayak price for 3 people"})
        last = messages[-1]
        self.assertEqual(last["content"], self.REPLY)
        self.assertTrue(last.get("punchline"))
        self.assertEqual(last.get("meme"), "broke")
        self.assertEqual(last["plan"]["activity_ids"], ["kayaking"])
        self.assertEqual(self.spoken, [self.REPLY])  # the punchline is never spoken
        state = at.session_state["voice_call_state"]
        self.assertEqual((state["turn_for"], state["awaiting"]), ("rec-1", ""))
        self.assertNotIn(last["punchline"], state["reply"])
        self.assertIsNone(db.get_tone_pref(PHONE))

    def test_spoken_plain_request_on_make_it_fun_still_speaks(self):
        at = self.app("just tell me the kayak price", toggle="Make it fun")
        self.assertEqual(self.spoken, [self.REPLY])
        self.assertEqual(at.session_state["voice_call_state"]["turn_for"], "rec-1")
        self.assertEqual(at.get("segmented_control")[0].value, "Straight answers")
        self.assertEqual(db.get_tone_pref(PHONE), "plain")
        last = at.session_state["messages"][-1]
        self.assertNotIn("punchline", last)
        self.assertNotIn("meme", last)

    def test_typed_turn_is_not_spoken(self):
        at = self.app("")  # no transcript waiting
        at.session_state["voice_call_state"] = voice_state(None, rec_id="")
        at.chat_input[0].set_value("What is the kayak price?").run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["voice_call_state"]["turn_for"], "")
        self.assertEqual(at.session_state["messages"][-1]["content"], self.REPLY)

    def test_spoken_medical_question_gets_no_humour(self):
        at = self.app("bro lol haha i have asthma can i kayak")
        last = at.session_state["messages"][-1]
        self.assertNotIn("punchline", last)
        self.assertNotIn("meme", last)


if __name__ == "__main__":
    unittest.main()
