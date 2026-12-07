"""Known bugs from the live app, each reproduced with a mocked model before the fix.
Bugs 1 (age read as group size) and 4 (repeated jokes / memes) are covered in tests/test_group_size_fix.py."""
import unittest

from tests import _env
from tests._env import CUSTOMER, chat, db, history

HELD = "Great news! I've held 4 places for you at 11:00 on Saturday 2026-12-12. The owner will confirm on WhatsApp."
BOOK = dict(customer_name="x", phone="x", activity="rafting", date="2026-12-12", time="11:00", group_size=4,
            summary="s", promised="p", needs_owner=False, ages=[20, 21, 22, 23], weights_kg=[60, 65, 70, 75])


def ask(texts, script):
    return chat.get_reply(history(*texts) if isinstance(texts, (list, tuple)) else texts,
                          client=_env.fake_client(script), customer=CUSTOMER)


class Bug2GroupSizeChange(unittest.TestCase):
    """A bigger group mid-chat: no yes until the new people's ages and weights are checked."""

    def setUp(self):
        _env.reset_db()

    def test_new_size_phrasings_get_no_yes(self):
        first = "rafting for 2, ages 20 and 21, 60 kg each"
        for change in ("we'll be 3, can we raft?", "we will be 3 now, all good?", "add one more person, can we raft?",
                       "one more friend is joining, still ok for rafting?", "make it 4, can we raft?",
                       "4 in total now, can we raft?", "plus one, can we all raft?"):
            with self.subTest(change):
                reply = ask([first, change], lambda **_: "Sure, your group is good to go!")
                self.assertIn("Before I can say yes", reply)

    def test_parsed_sizes(self):
        cases = {"we'll be 3": 3, "we will be 4 now": 4, "make it 5": 5, "6 in total": 6, "7 total": 7}
        for text, size in cases.items():
            self.assertEqual(chat.facts_from_message(text)[2], size, text)
        self.assertEqual(chat.chat_facts(["rafting for 2", "add one more person"])[2], 3)
        self.assertEqual(chat.chat_facts(["we are 4", "two more friends are coming"])[2], 6)

    def test_complete_new_info_still_yes(self):
        reply = ask(["rafting for 2, ages 20 and 21, 60 kg each",
                     "we'll be 3, the third is 22 and 70 kg. ages 20, 21 and 22, weights 60 kg, 60 kg, 70 kg"],
                    lambda **_: "Yes, all 3 of you can raft!")
        self.assertEqual(reply, "Yes, all 3 of you can raft!")


class Bug3Capacity(unittest.TestCase):
    """Fewer places than the group, or a full slot: places left and slots that fit, always, from code."""

    def setUp(self):
        _env.reset_db()

    def save_script(self, size, reply="Sorry, that doesn't work, anything else?"):
        def script(tools, **_):
            tools["save_enquiry"](**{**BOOK, "group_size": size, "ages": [20] * size, "weights_kg": [60] * size})
            return reply
        return script

    def test_fewer_places_than_group(self):
        reply = ask(["rafting 12 dec 11:00 for 6, all 20, 60 kg"], self.save_script(6))
        self.assertIn("4 places left", reply)
        self.assertIn("2026-12-13", reply)
        self.assertIn("10:00", reply)
        self.assertEqual(db.list_enquiries(), [])

    def test_full_slot(self):
        chat.save_enquiry(**{**BOOK, "customer_name": "B", "phone": "9123456789"})  # takes the last 4 places
        reply = ask(["rafting 12 dec 11:00 for 2, ages 20 21, 60 kg each"], self.save_script(2))
        self.assertIn("no places left", reply)
        self.assertIn("2026-12-12", reply)  # another slot that day fits a group of 2
        self.assertNotIn("I've held", reply)

    def test_good_model_reply_is_kept(self):
        good = "Sorry, the 11:00 slot on 12 Dec has 4 places left. The 10:00 slot on 13 Dec has room for 6."
        self.assertEqual(ask(["rafting for 6"], self.save_script(6, good)), good)

    def test_retry_into_a_slot_that_fits_is_kept(self):
        def script(tools, **_):
            tools["save_enquiry"](**{**BOOK, "group_size": 6, "ages": [20] * 6, "weights_kg": [60] * 6})
            tools["save_enquiry"](**{**BOOK, "date": "2026-12-13", "time": "10:00", "group_size": 6,
                                     "ages": [20] * 6, "weights_kg": [60] * 6})
            return "I've held 6 places at 10:00 on 13 Dec."
        self.assertEqual(ask(["rafting for 6, all 20, 60 kg"], script), "I've held 6 places at 10:00 on 13 Dec.")


class Bug5NoWeightAskAfterHold(unittest.TestCase):
    def setUp(self):
        _env.reset_db()

    def test_hold_reply_not_rewritten_after_incomplete_check(self):
        def script(tools, **_):
            tools["check_rules"](activity_id="rafting", ages=[20, 21, 22, 23])  # incomplete: no weights yet
            tools["save_enquiry"](**BOOK)
            return HELD
        reply = ask(["rafting saturday 11:00, ages 20 21 22 23, weights 60 65 70 75 kg, 4 people"], script)
        self.assertEqual(reply, HELD)
        self.assertEqual(db.list_enquiries()[0]["hold"], 4)

    def test_other_activity_still_guarded(self):
        def script(tools, **_):
            tools["check_rules"](activity_id="kayaking", ages=[20])
            tools["save_enquiry"](**BOOK)
            return "Great news! Kayaking is fine too and I've held rafting."
        reply = ask(["rafting saturday 11:00 for 4, ages 20 21 22 23, 60 65 70 75 kg; kayaking too?"], script)
        self.assertIn("Before I can say yes", reply)

    def test_no_verdict_still_wins(self):
        def script(tools, **_):
            tools["check_rules"](activity_id="rafting", ages=[12])
            return "Yes! Rafting is fine."
        self.assertTrue(ask(["my son is 12, rafting?"], script).startswith("No."))


class Bug6Normalise(unittest.TestCase):
    def setUp(self):
        _env.reset_db()

    def save(self, **over):
        def script(tools, **_):
            script.r = tools["save_enquiry"](**{**BOOK, **over})
            return "ok"
        ask(["rafting saturday for 4, ages 20 21 22 23, weights 60 65 70 75 kg"], script)
        return script.r

    def test_time_and_activity_variants_hold(self):
        for over in ({"time": "11:00 AM"}, {"time": "11 am"}, {"time": "11am"}, {"time": "11.00"},
                     {"activity": "River Rafting"}, {"activity": "river rafting", "time": "11:00 am"},
                     {"activity": "Rafting"}, {"time": "3 PM"}, {"time": "3:00pm"}):
            with self.subTest(over):
                _env.reset_db()
                r = self.save(**over)
                self.assertEqual((r["saved"], r["status"], r["hold"]), (True, "confirmed_by_data", 4), r)
                row = db.list_enquiries()[0]
                self.assertEqual(row["activity"], "rafting")
                self.assertIn(row["time"], ("11:00", "15:00"))

    def test_other_tools_normalised(self):
        def script(tools, **_):
            script.slots = tools["check_slots"](activity_id="River Rafting", date="2026-12-12")
            script.rules = tools["check_rules"](activity_id="Lake Kayaking", ages=[12])
            return "ok"
        ask(["rafting and kayaking?"], script)
        self.assertNotIn("error", script.slots)
        self.assertEqual(script.rules["verdict"], "incomplete")

    def test_unknown_values_left_alone(self):
        r = self.save(time="7 pm")  # no 19:00 slot: still saved as open, nothing held, as before
        self.assertEqual((r["saved"], r["status"], r["hold"]), (True, "open", 0))
        def script(tools, **_):
            script.r = tools["check_rules"](activity_id="bungee", ages=[20])
            return "ok"
        ask(["bungee?"], script)
        self.assertIn("error", script.r)


if __name__ == "__main__":
    unittest.main()
