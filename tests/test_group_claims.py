"""README claims about group size, checked with a mocked model: an update reuses the same enquiry, groups of 10 or
more go to the owner, and a group-size update gets no "yes" before the new person is checked."""
import unittest

from tests import _env
from tests._env import CUSTOMER, PHONE, chat, db, history, reply_with

BASE = dict(customer_name="A", phone=PHONE, activity="rafting", summary="s", promised="p", needs_owner=False)


def save(size, date="2026-12-12", time="11:00"):
    return chat.save_enquiry(**BASE, date=date, time=time, group_size=size, ages=[20] * size,
                             weights_kg=[60] * size)


class GroupSize(unittest.TestCase):
    def setUp(self):
        _env.reset_db()

    def test_changed_group_size_updates_same_enquiry(self):
        first, second = save(2), save(3)
        self.assertEqual(first["enquiry_id"], second["enquiry_id"])
        rows = db.list_enquiries()
        self.assertEqual([(r["group_size"], r["hold"]) for r in rows], [(3, 3)])

    def test_group_of_ten_goes_to_owner(self):
        self.assertEqual(chat.check_rules("rafting", [20] * 10, 10, [60] * 10)["verdict"], "owner")
        r = save(10, date="2026-12-13", time="10:00")  # a slot with 12 free places
        self.assertEqual((r["saved"], r["status"], r["hold"]), (True, "needs_owner", 0))

    def test_group_update_gets_no_yes_before_check(self):
        # Was a known limit: ages and weights for 2 people, then "we'll be 3" let a "yes" through. Fixed: the new
        # size is read in code, so the third person's age and weight are asked for first.
        reply = chat.get_reply(history("rafting for 2, ages 20 and 21, 60 kg each", "we'll be 3, can we raft?"),
                               client=reply_with("Sure, your group of 3 is good to go!"), customer=CUSTOMER)
        self.assertIn("Before I can say yes", reply)
        # save_enquiry itself still refuses to hold places without the third person's age.
        r = chat.save_enquiry(**BASE, date="2026-12-12", time="11:00", group_size=3, ages=[20, 21],
                              weights_kg=[60, 60, 60])
        self.assertEqual((r["saved"], r["reason"]), (False, "missing_info"))

if __name__ == "__main__":
    unittest.main()
