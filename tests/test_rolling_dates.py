"""Rolling slot dates: the sample slots in data/resort.json move forward by whole weeks so the earliest slot is the
next upcoming Saturday or later. Weekdays, times, capacities and booked counts stay the same. The file is never
changed. "today" is fixed in the tests (PAWNA_TODAY, set in tests/_env.py)."""
import json
import os
import sqlite3
import unittest
from contextlib import closing
from datetime import date, timedelta
from unittest import mock

import config
import squad_story as story
from enquiry import rolling
from tests import _env
from tests._env import chat

RAW = json.loads(config.DATA_PATH.read_text(encoding="utf-8"))


def slots(data):
    return [(a["id"], s) for a in data["activities"] for s in a["slots"]]


def pattern(data):
    """Everything about the slots except the date itself, plus the weekday."""
    return [(aid, s["slot_id"], s["time"], s["capacity"], s["booked"], date.fromisoformat(s["date"]).strftime("%A"))
            for aid, s in slots(data)]


class Shift(unittest.TestCase):
    def test_tests_run_on_a_fixed_today(self):
        self.assertEqual(os.environ.get("PAWNA_TODAY"), "2026-12-07")
        self.assertEqual(rolling.today(), date(2026, 12, 7))
        self.assertEqual(chat._today(), date(2026, 12, 7))

    def test_no_shift_before_the_file_dates(self):
        self.assertEqual(rolling.roll_dates(RAW, date(2026, 12, 7)), RAW)
        self.assertEqual(rolling.roll_dates(RAW, date(2026, 12, 12)), RAW)  # Saturday itself: today's slots stay
        self.assertEqual(chat.DATA["activities"], RAW["activities"])

    def test_after_the_weekend_the_slots_move_to_the_next_saturday(self):
        cases = {date(2026, 12, 13): 7, date(2026, 12, 14): 7, date(2026, 12, 19): 7, date(2026, 12, 20): 14,
                 date(2027, 3, 3): 84, date(2030, 1, 1): None}
        for today, shift in cases.items():
            with self.subTest(today=today):
                rolled = rolling.roll_dates(RAW, today)
                days = {date.fromisoformat(s["date"]) for _, s in slots(rolled)}
                earliest = min(days)
                self.assertEqual(earliest.strftime("%A"), "Saturday")
                self.assertGreaterEqual(earliest, today)
                self.assertLess((earliest - today).days, 7)  # the next upcoming Saturday, not later
                if shift is not None:
                    self.assertEqual(earliest, date(2026, 12, 12) + timedelta(days=shift))
                self.assertEqual(pattern(rolled), pattern(RAW))
                # nothing else in the data changes
                self.assertEqual({k: v for k, v in rolled.items() if k != "activities"},
                                 {k: v for k, v in RAW.items() if k != "activities"})

    def test_roll_never_changes_its_input_or_the_file(self):
        before = config.DATA_PATH.read_bytes()
        copy = json.loads(json.dumps(RAW))
        rolling.roll_dates(copy, date(2027, 1, 1))
        self.assertEqual(copy, RAW)
        self.assertEqual(config.DATA_PATH.read_bytes(), before)

    def test_shift_date_helper(self):
        self.assertEqual(rolling.shift_date("2026-12-12", 14), "2026-12-26")
        self.assertIsNone(rolling.shift_date(None, 7))


class EveryReaderRolls(unittest.TestCase):
    """The chat data, the owner page data, Squad Story and the seed script all see the same rolled dates."""

    LATER = "2027-01-06"  # a Wednesday: the slots move to Saturday 9 and Sunday 10 January 2027

    def setUp(self):
        _env.reset_db()

    def test_chat_tools_and_story_after_the_dates_pass(self):
        with mock.patch.dict(os.environ, {"PAWNA_TODAY": self.LATER}):
            chat.refresh_dates()
            try:
                self.assertEqual(rolling.today(), date(2027, 1, 6))
                result = chat.check_slots("rafting", "2027-01-09")
                self.assertEqual([s["time"] for s in result["slots"]], ["08:00", "11:00", "15:00"])
                self.assertEqual(result["weekday"], "Saturday")
                none = chat.check_slots("rafting", "2026-12-12")  # the old date has gone
                self.assertEqual(none["slots"], [])
                saved = chat.save_enquiry("A", _env.PHONE, "rafting", "2027-01-09", "15:00", 2, "s", "p", False,
                                          ages=[20, 21], weights_kg=[60, 70])
                self.assertTrue(saved["saved"] and saved["hold"], saved)
                plan = story.build_plan(["rafting"], 2, "2027-01-09", "15:00", held=2)
                self.assertIsNotNone(plan)
                self.assertEqual(plan["date"], "2027-01-09")
            finally:
                os.environ["PAWNA_TODAY"] = "2026-12-07"
                chat.refresh_dates()
        self.assertEqual(chat.DATA["activities"], RAW["activities"])

    def test_safety_rules_unchanged_after_rolling(self):
        with mock.patch.dict(os.environ, {"PAWNA_TODAY": self.LATER}):
            chat.refresh_dates()
            try:
                no = chat.check_rules("rafting", [12], 1, [40])
                self.assertEqual(no["verdict"], "no")
                self.assertIn("minimum age of 14", no["verdict_text"])
            finally:
                os.environ["PAWNA_TODAY"] = "2026-12-07"
                chat.refresh_dates()

    def test_seed_script_uses_the_rolled_dates(self):
        from scripts import seed_demo
        with mock.patch.dict(os.environ, {"PAWNA_TODAY": self.LATER}):
            try:
                counts = seed_demo.seed(_env.TMP / "seed-rolled.db", reset=True)
            finally:
                _env.db.DB_PATH = _env.TMP / "test.db"
        self.assertEqual(sum(counts.values()), 5)
        with closing(sqlite3.connect(_env.TMP / "seed-rolled.db")) as conn:
            dates = {d for (d,) in conn.execute("SELECT date FROM enquiries WHERE date IS NOT NULL")}
        self.assertEqual(dates, {"2027-01-09", "2027-01-10"})

    def test_owner_page_reads_rolled_data(self):
        source = (_env.ROOT / "pages" / "owner.py").read_text()
        self.assertIn("rolling.read_operator_data", source)
        self.assertNotIn("json.load(f)", source)


if __name__ == "__main__":
    unittest.main()
