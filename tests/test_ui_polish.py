"""Customer UI polish: design tokens and contrast, header, empty state, typing state, busy notice, slot cards from
check_slots, the booking card after a hold, chips hidden on serious topics, page title and favicon. Mocked model."""
import filecmp
import re
import unittest

import ui
from tests import _env
from tests._env import CUSTOMER, PHONE, chat, db, history

BOOK = dict(customer_name="x", phone="x", activity="rafting", date="2026-12-12", time="11:00", group_size=4,
            summary="s", promised="p", needs_owner=False, ages=[20, 21, 22, 23], weights_kg=[60, 65, 70, 75])
HELD = "I've held 4 places for you at 11:00 on Saturday 2026-12-12. The owner will confirm on WhatsApp."


class DesignSystem(unittest.TestCase):
    def test_palette(self):
        self.assertEqual((ui.CREAM, ui.INK, ui.RED, ui.GOLD), ("#FCF3DD", "#161311", "#C95B45", "#E5B94E"))
        for colour in (ui.CREAM, ui.INK, ui.RED, ui.GOLD):
            self.assertIn(colour, ui.CSS)

    def test_text_pairs_meet_wcag_aa(self):
        for name, (fg, bg) in ui.TEXT_PAIRS.items():
            self.assertGreaterEqual(ui.contrast_ratio(fg, bg), 4.5, name)

    def test_brand_red_never_carries_small_text(self):
        # #C95B45 fails AA for normal text with white and ink, so it is used for borders, bars and big headings.
        self.assertLess(ui.contrast_ratio(ui.WHITE, ui.RED), 4.5)
        self.assertNotRegex(ui.CSS, r"color:\s*#C95B45;\s*(?!.*large)")  # never a text colour in the CSS...
        self.assertIn(".pv-header h1 em { font-style: normal; color: #C95B45; }", ui.CSS)  # ...except the big title

    def test_fonts_borders_focus(self):
        self.assertIn("font-family: 'Poppins'", ui.CSS)
        for name in ("Poppins-Medium.ttf", "Poppins-Bold.ttf"):
            self.assertIn(f"/app/static/fonts/{name}", ui.CSS)
            self.assertTrue(filecmp.cmp(_env.ROOT / "static" / "fonts" / name, _env.ROOT / "assets" / "fonts" / name,
                                        shallow=False))
        self.assertIn("enableStaticServing = true", (_env.ROOT / ".streamlit" / "config.toml").read_text())
        self.assertNotIn("fonts.googleapis.com", ui.CSS)  # no third-party font request
        self.assertIn(":focus-visible", ui.CSS)
        self.assertIn("2px solid #161311", ui.CSS)
        self.assertIn("4px 4px 0 #161311", ui.CSS)
        self.assertIn("@media (max-width: 640px)", ui.CSS)
        self.assertIn("prefers-reduced-motion", ui.CSS)

    def test_components_escape_values(self):
        out = ui.slot_cards_html([{"activity": "<b>x</b>", "price": 900, "date": "2026-12-12", "weekday": "Saturday",
                                   "time": "11:00", "remaining": 3, "capacity": 12}])
        self.assertNotIn("<b>x</b>", out)
        self.assertIn("3 places left", out)
        self.assertIn('style="width:25%"', out)
        self.assertIn("Full", ui.slot_cards_html([{"activity": "a", "price": 1, "date": "d", "weekday": "w",
                                                   "time": "t", "remaining": 0, "capacity": 6}]))


class SlotCards(unittest.TestCase):
    def setUp(self):
        _env.reset_db()

    def details(self, text, script):
        return chat.get_reply_details(history(text), client=_env.fake_client(script), sleep=lambda s: None,
                                      customer=CUSTOMER, tone=None)

    def test_cards_from_check_slots(self):
        def script(tools, **_):
            tools["check_slots"](activity_id="rafting", date="2026-12-12")
            return "Saturday has rafting at 08:00, 10:00, 11:00 and 15:00."
        cards = self.details("rafting saturday slots?", script)["slots"]
        rafting = next(a for a in chat.DATA["activities"] if a["id"] == "rafting")
        expected = [s["time"] for s in rafting["slots"] if s["date"] == "2026-12-12"]
        self.assertEqual([c["time"] for c in cards], expected)
        for c in cards:
            self.assertEqual((c["activity"], c["price"], c["date"]), (rafting["name"], 900, "2026-12-12"))
            self.assertIn("remaining", c)
            self.assertIn("capacity", c)

    def test_cards_without_a_date_and_at_most_six(self):
        def script(tools, **_):
            tools["check_slots"](activity_id="rafting")
            tools["check_slots"](activity_id="rafting")  # the same lookup twice: no duplicate cards
            return "Here are the next dates."
        cards = self.details("when can we raft?", script)["slots"]
        self.assertLessEqual(len(cards), chat.MAX_SLOT_CARDS)
        self.assertEqual(len(cards), len({(c["date"], c["time"]) for c in cards}))

    def test_no_cards_on_refusal_owner_or_error(self):
        def refused(tools, **_):
            tools["check_slots"](activity_id="rafting", date="2026-12-12")
            return "Yes, your 12-year-old can raft!"
        self.assertEqual(self.details("Can my 12-year-old raft on Saturday?", refused)["slots"], [])

        def owner(tools, **_):
            tools["check_slots"](activity_id="rafting", date="2026-12-12")
            tools["request_owner_action"](name="x", phone="x", kind="refund", summary="refund")
            return "Passed to the owner."
        self.assertEqual(self.details("refund please", owner)["slots"], [])
        self.assertEqual(self.details("slots?", lambda **_: ValueError("boom"))["slots"], [])


class Page(unittest.TestCase):
    def setUp(self):
        _env.reset_db()
        db.upsert_customer(PHONE, CUSTOMER["name"], "", "", None, "")
        self.saved = (chat.TONE_MODE, chat.SQUAD_STORY, chat.get_reply_details)
        chat.TONE_MODE = chat.SQUAD_STORY = True
        self.script = lambda **_: "Lake Kayaking is Rs 500 per person."
        real = self.saved[2]
        chat.get_reply_details = lambda m, customer=None, tone=None, **_: real(
            m, client=_env.fake_client(self.script), sleep=lambda s: None, customer=customer, tone=tone)

    def tearDown(self):
        chat.TONE_MODE, chat.SQUAD_STORY, chat.get_reply_details = self.saved

    def app(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(_env.ROOT / "pages" / "chat.py"), default_timeout=60)
        at.session_state["role"], at.session_state["phone"] = "customer", PHONE
        at.session_state["name"], at.session_state["returning"] = CUSTOMER["name"], False
        at.run()
        self.assertFalse(at.exception)
        return at

    def html(self, at):
        """Page markup from st.html, without the page's own <style> and <script> blocks."""
        return "\n".join(e.proto.body for e in at.get("html")
                         if not e.proto.body.lstrip().startswith(("<style", "<script")))

    def test_header_and_empty_state(self):
        at = self.app()
        page = self.html(at)
        self.assertIn('<h1>Pawna Lake <em>Adventures</em></h1>', page)
        self.assertIn('<span class="pv-badge">Concept</span>', page)
        self.assertIn("From I can&#x27;t to I just did", page)
        self.assertIn("Made-up demo data, no payments", page)
        self.assertIn("pv-empty", page)
        at.chat_input[0].set_value("kayak price?").run()
        self.assertNotIn("pv-empty", self.html(at))
        self.assertNotIn("pv-typing", self.html(at))  # the typing indicator is gone once the reply is in

    def test_slot_cards_on_page(self):
        def script(tools, **_):
            tools["check_slots"](activity_id="rafting", date="2026-12-12")
            return "Saturday has three rafting slots."
        self.script = script
        at = self.app()
        at.chat_input[0].set_value("rafting saturday slots?").run()
        page = self.html(at)
        rafting = next(a for a in chat.DATA["activities"] if a["id"] == "rafting")
        n = len([s for s in rafting["slots"] if s["date"] == "2026-12-12"])
        self.assertEqual(len(re.findall(r'class="pv-card(?: full)?"', page)), n)
        self.assertIn("Rs 900 per person", page)
        self.assertIn("places left", page)
        self.assertEqual(len(at.session_state["messages"][-1]["slots"]), n)

    def test_booking_card_after_hold(self):
        def script(tools, **_):
            tools["save_enquiry"](**BOOK)
            return HELD
        self.script = script
        at = self.app()
        at.chat_input[0].set_value("rafting saturday 11:00 for 4, ages 20 21 22 23, 60 65 70 75 kg").run()
        page = self.html(at)
        self.assertIn(ui.BOOKING_HELD, page)
        self.assertIn("River Rafting", page)
        self.assertIn("Rs 3,600", page)
        self.assertNotIn(PHONE, page)
        self.assertNotIn("Asha", page.split("pv-booking", 1)[1])

    def test_no_booking_card_without_hold(self):
        at = self.app()
        at.chat_input[0].set_value("kayak price for 2?").run()
        self.assertNotIn("pv-booking", self.html(at))

    def test_busy_notice(self):
        self.script = lambda **_: _env.ApiError(503, "UNAVAILABLE")
        at = self.app()
        at.chat_input[0].set_value("hi").run()
        self.assertEqual(at.session_state["messages"][-1]["content"], chat.BUSY_MESSAGE)
        page = self.html(at)
        self.assertIn("pv-notice-busy", page)
        self.assertIn("Give me a few seconds.", page)
        self.assertTrue(chat.BUSY_MESSAGE.startswith("Give me a few seconds"))

    def test_error_notice(self):
        self.script = lambda **_: ValueError("boom")
        at = self.app()
        at.chat_input[0].set_value("hi").run()
        self.assertIn("pv-notice-error", self.html(at))
        self.assertNotIn("boom", self.html(at))

    def test_chips_back_after_a_normal_reply(self):
        at = self.app()
        at.chat_input[0].set_value("I want a refund").run()
        self.assertFalse(any((b.key or "").startswith("chip-") for b in at.button))
        at.chat_input[0].set_value("kayak price?").run()
        self.assertIn("chip-0", {b.key for b in at.button})


class PageTitle(unittest.TestCase):
    def test_title_and_favicon(self):
        source = (_env.ROOT / "app.py").read_text()
        self.assertIn('page_icon="assets/favicon.png"', source)
        self.assertIn("Enquiry desk", source)
        self.assertTrue((_env.ROOT / "assets" / "favicon.png").exists())
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(_env.ROOT / "app.py"), default_timeout=60).run()
        self.assertFalse(at.exception)


if __name__ == "__main__":
    unittest.main()
