"""Reaching Squad Story: the button after a booking, typed requests answered in code (zero model calls), the
persistent top button, the story source (newest holding / owner-confirmed enquiry, else the chat's plan)."""
import re
import sqlite3
import unittest
from contextlib import closing

from tests import _env
from tests._env import CUSTOMER, PHONE, chat, db, history
from tests.test_squad_story import story_doc
import squad_story as story

HELD = "I've held 4 places for you at 11:00 on Saturday 2026-12-12 (in 6 days). The owner will confirm on WhatsApp."
BOOK = dict(customer_name=CUSTOMER["name"], phone=PHONE, activity="rafting", date="2026-12-12", time="11:00",
            group_size=4, summary="rafting for 4", promised="held", needs_owner=False, ages=[20, 21, 22, 23],
            weights_kg=[60, 65, 70, 75])
PHRASES = ("squad story", "make my squad story", "Squad story?", "story card", "squad stroy")


def book(**over):
    r = chat.save_enquiry(**{**BOOK, **over})
    assert r["saved"] and r["hold"], r
    return r["enquiry_id"]


def db_dump():
    with closing(sqlite3.connect(db.DB_PATH)) as conn:
        return {t: conn.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in ("enquiries", "customers")}


def digits_only(s):
    return re.sub(r"\D", "", s)


class PageCase(unittest.TestCase):
    """The chat page with a scripted model; counts every model call."""
    script = staticmethod(lambda **_: "Lake Kayaking is Rs 500 per person.")

    def setUp(self):
        _env.reset_db()
        db.upsert_customer(PHONE, CUSTOMER["name"], "", "", None, "")
        self.saved = (chat.TONE_MODE, chat.SQUAD_STORY, chat.get_reply_details, chat.get_reply)
        chat.TONE_MODE = chat.SQUAD_STORY = True
        self.calls = []
        real_details, real_reply = self.saved[2], self.saved[3]

        def client():
            def counted(**kw):
                self.calls.append(kw["contents"])
                return type(self).script(**kw)
            return _env.fake_client(counted)
        chat.get_reply_details = lambda m, customer=None, tone=None, **_: real_details(m, client=client(),
                                                                                         customer=customer, tone=tone)
        chat.get_reply = lambda m, customer=None, **_: real_reply(m, client=client(), customer=customer)

    def tearDown(self):
        chat.TONE_MODE, chat.SQUAD_STORY, chat.get_reply_details, chat.get_reply = self.saved

    def app(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(_env.ROOT / "pages" / "chat.py"), default_timeout=60)
        at.session_state["role"], at.session_state["phone"] = "customer", PHONE
        at.session_state["name"], at.session_state["returning"] = CUSTOMER["name"], False
        at.run()
        self.assertFalse(at.exception)
        return at

    def say(self, at, text):
        at.chat_input[0].set_value(text).run()
        self.assertFalse(at.exception)
        return at.session_state["messages"][-1]

    def assert_story(self, at, *must):
        doc = story_doc(at)
        self.assertEqual(doc.count('<section class="page'), 6)
        clean = re.sub(r'"png": "[A-Za-z0-9+/=]*"', '"png": ""', doc)
        self.assertNotIn(PHONE, digits_only(clean))
        for word in CUSTOMER["name"].split():
            self.assertNotIn(word.lower(), clean.lower())
        for s in must:
            self.assertIn(s, doc)
        return doc

    def has_story(self, at):
        try:
            story_doc(at)
            return True
        except IndexError:
            return False


def booking_script(tools, **_):
    tools["save_enquiry"](**{**BOOK, "customer_name": "x", "phone": "x"})
    return HELD


class AfterBooking(PageCase):
    script = staticmethod(booking_script)

    def test_button_after_booking_opens_six_pages_from_the_booking(self):
        at = self.app()
        self.assertTrue(at.button(key="story-top").disabled)  # nothing booked yet
        msg = self.say(at, "rafting saturday 11:00 for 4, ages 20 21 22 23, 60 65 70 75 kg")
        self.assertEqual(msg["content"], HELD)
        self.assertEqual(msg["plan"]["held"], 4)
        self.assertFalse(at.button(key="story-top").disabled)  # enabled right after the booking
        at.button(key="story-open-1").click().run()
        self.assertFalse(at.exception)
        self.assert_story(at, "River Rafting", "Rs 900", "Rs 3,600", story.NOT_BOOKED)

    def test_typed_requests_after_booking_show_story_with_zero_model_calls(self):
        book()
        for phrase in PHRASES:
            with self.subTest(phrase):
                self.calls.clear()
                at = self.app()
                before = db_dump()
                msg = self.say(at, phrase)
                self.assertEqual(self.calls, [])
                self.assertEqual(msg["content"], chat.STORY_SHOWN)
                self.assertTrue(msg["local"])
                self.assertEqual(at.session_state["messages"][-2], {"role": "user", "content": phrase, "local": True})
                self.assert_story(at, "River Rafting", "Rs 3,600", story.NOT_BOOKED)
                self.assertEqual(db_dump(), before)  # no write, no new hold

    def test_story_survives_reruns_and_is_never_sent_to_the_model(self):
        book()
        at = self.app()
        self.say(at, "squad story")
        at.run()
        self.assertTrue(self.has_story(at))
        self.say(at, "what time should we arrive?")
        self.assertEqual(len(self.calls), 1)
        sent = [p.text for c in self.calls[0] for p in c.parts]
        self.assertNotIn("squad story", sent)
        self.assertNotIn(chat.STORY_SHOWN, sent)
        self.assertEqual(sent, ["what time should we arrive?"])


class NoSource(PageCase):
    def test_typed_requests_without_booking_get_code_reply(self):
        for phrase in PHRASES:
            with self.subTest(phrase):
                self.calls.clear()
                at = self.app()
                msg = self.say(at, phrase)
                self.assertEqual(self.calls, [])
                self.assertEqual(msg["content"], chat.STORY_NO_SOURCE)
                self.assertNotIn("plan", msg)
                self.assertFalse(self.has_story(at))

    def test_top_button_disabled_with_hint(self):
        at = self.app()
        self.assertTrue(at.button(key="story-top").disabled)
        self.assertIn("Book something first", [c.value for c in at.caption])

    def test_released_done_or_cancel_requested_is_not_a_source(self):
        for close in (db.release, db.mark_done,
                      lambda i: chat.request_owner_action(CUSTOMER["name"], PHONE, "cancel", "plans changed")):
            with self.subTest(close=getattr(close, "__name__", "cancel")):
                _env.reset_db()
                close(book())
                self.assertIsNone(chat.booking_story_source(PHONE))
                at = self.app()
                self.assertTrue(at.button(key="story-top").disabled)
                self.assertEqual(self.say(at, "squad story")["content"], chat.STORY_NO_SOURCE)
                self.assertEqual(self.calls, [])

    def test_top_button_opens_story_without_writes(self):
        book()
        at = self.app()
        before = db_dump()
        at.button(key="story-top").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(at.session_state["messages"][-1]["content"], chat.STORY_SHOWN)
        self.assert_story(at, "River Rafting")
        at.button(key=f"story-shuffle-{len(at.session_state['messages']) - 1}").click().run()
        self.assertEqual(db_dump(), before)
        self.assertEqual(self.calls, [])


class Sources(unittest.TestCase):
    def setUp(self):
        _env.reset_db()

    def test_newest_holding_enquiry_wins_over_session_plan(self):
        book()
        session = {"activity_ids": ["kayaking"], "people": 2, "date": None, "time": None, "held": 0, "budget": None,
                   "status": None}
        src = chat.story_source(PHONE, session)
        self.assertEqual((src["activity_ids"], src["people"], src["held"], src["status"]),
                         (["rafting"], 4, 4, "confirmed_by_data"))
        self.assertEqual(chat.story_source("9123456789", session)["activity_ids"], ["kayaking"])
        self.assertIsNone(chat.story_source("9123456789", None))

    def test_owner_confirmed_says_so(self):
        db.confirm_by_owner(book(), chat._find_slot)
        src = chat.booking_story_source(PHONE)
        self.assertEqual(src["status"], "confirmed_by_owner")
        plan = story.build_plan(src["activity_ids"], src["people"], src["date"], src["time"], src["held"],
                                status=src["status"])
        doc = story.story_html(plan, "Crew")
        self.assertIn("Confirmed by the owner", doc)
        self.assertNotIn(story.NOT_BOOKED, doc)
        self.assertIn("Confirmed by the owner", story.share_text(plan))
        self.assertIn("Confirmed by the owner · Made-up demo data", story.build_card(plan, "Crew").texts)

    def test_unknown_group_size_asks(self):
        self.assertEqual(chat.story_reply({"activity_ids": ["rafting"], "people": None})[0], chat.STORY_ASK_GROUP)
        self.assertEqual(chat.story_reply(None), (chat.STORY_NO_SOURCE, None))
        with closing(sqlite3.connect(db.DB_PATH)) as conn:
            conn.execute("INSERT INTO enquiries (created_at, phone, activity, date, time, group_size, status, hold) "
                         "VALUES ('2026-12-06', ?, 'rafting', '2026-12-12', '11:00', NULL, 'confirmed_by_owner', 0)",
                         (PHONE,))
            conn.commit()
        self.assertEqual(chat.story_reply(chat.story_source(PHONE))[0], chat.STORY_ASK_GROUP)

    def test_story_prices_come_from_resort(self):
        book()
        src = chat.booking_story_source(PHONE)
        plan = story.build_plan(src["activity_ids"], src["people"], src["date"], src["time"], src["held"])
        price = next(a["price_per_person_inr"] for a in story.resort()["activities"] if a["id"] == "rafting")
        self.assertEqual((plan["per_person"], plan["total"]), (price, price * 4))


class ButtonStillHidden(unittest.TestCase):
    """No plan (so no button) under a refusal, an owner hand-off, a guard rewrite or an error."""

    def setUp(self):
        _env.reset_db()

    def details(self, text, script):
        return chat.get_reply_details(history(text), client=_env.fake_client(script), sleep=lambda s: None,
                                      customer=CUSTOMER, tone=None)

    def test_hidden(self):
        cases = {
            "refusal": ("Can my 12-year-old raft? Price?", lambda **_: "Yes! River Rafting is Rs 900 per person."),
            "owner hand-off": ("refund please", lambda tools, **_: (tools["request_owner_action"](
                name="x", phone="x", kind="refund", summary="refund"), "Passed to the owner. Rafting Rs 900 per person.")[1]),
            "group of 10": ("rafting for 10", lambda tools, **_: (tools["save_enquiry"](**{
                **BOOK, "customer_name": "x", "phone": "x", "group_size": 10, "ages": [20] * 10,
                "weights_kg": [60] * 10}), "Passed to the owner.")[1]),
            "guard rewrite": ("ages 20 21 22 23 rafting for 4", lambda tools, **_: (tools["check_rules"](
                activity_id="rafting", ages=[20, 21, 22, 23]), tools["save_enquiry"](**{**BOOK, "customer_name": "x",
                "phone": "x"}), "Great news! " + HELD)[2]),
            "error": ("rafting price?", lambda **_: ValueError("boom")),
            "busy": ("rafting price?", lambda **_: _env.ApiError(503, "UNAVAILABLE")),
        }
        for name, (text, script) in cases.items():
            with self.subTest(name):
                _env.reset_db()
                self.assertIsNone(self.details(text, script)["plan"])

    def test_still_not_a_story_request(self):
        for text in ("rafting price?", "my 12 year old wants to raft, can she? that's my story", "history", ""):
            self.assertFalse(chat.is_story_request(text))


class SquadStoryOff(PageCase):
    def setUp(self):
        super().setUp()
        chat.SQUAD_STORY = False

    def test_off_sends_to_model_as_before(self):
        book()
        at = self.app()
        self.assertEqual([b for b in at.button if b.key == "story-top"], [])
        msg = self.say(at, "squad story")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(at.session_state["messages"][-2], {"role": "user", "content": "squad story"})
        self.assertNotIn("local", msg)
        self.assertNotIn("plan", msg)
        self.assertFalse(self.has_story(at))


if __name__ == "__main__":
    unittest.main()
