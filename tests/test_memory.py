"""tone_pref memory: saved only from an explicit choice; the migration keeps existing rows."""
import sqlite3
import unittest
from contextlib import closing

import tone
from tests import _env
from tests._env import CUSTOMER, PHONE, chat, db, history


class ToneMemory(unittest.TestCase):
    def setUp(self):
        _env.reset_db()
        db.upsert_customer(PHONE, "Asha", "kayaking", "2026-12-12", 2, "notes")

    def test_column_is_null_by_default(self):
        self.assertIsNone(db.get_customer(PHONE)["tone_pref"])

    def test_explicit_choice_saved(self):
        db.set_tone_pref(PHONE, "fun")
        self.assertEqual(db.get_tone_pref(PHONE), "fun")
        db.set_tone_pref(PHONE, "plain")
        self.assertEqual(db.get_tone_pref(PHONE), "plain")

    def test_only_plain_or_fun(self):
        for bad in ("auto", "", None, "funny"):
            with self.assertRaises(ValueError):
                db.set_tone_pref(PHONE, bad)

    def test_inference_never_saves(self):
        msgs = ["bro im broke lol 😂", "haha yaar"]
        self.assertEqual(tone.read_tone(msgs, "auto", None)["mode"], "fun")
        chat.get_reply_details(history(*msgs), client=_env.reply_with("Kayaking is Rs 500 per person."),
                               customer=CUSTOMER, tone=tone.read_tone(msgs))
        self.assertIsNone(db.get_customer(PHONE)["tone_pref"])

    def test_bot_memory_save_keeps_tone_pref(self):
        db.set_tone_pref(PHONE, "plain")
        chat.save_customer_memory(PHONE, "Asha", "rafting", "2026-12-13", 3, "new notes")
        record = db.get_customer(PHONE)
        self.assertEqual((record["tone_pref"], record["last_activity"]), ("plain", "rafting"))

    def test_set_does_not_touch_other_fields(self):
        before = db.get_customer(PHONE)
        db.set_tone_pref(PHONE, "fun")
        after = db.get_customer(PHONE)
        self.assertEqual({k: v for k, v in after.items() if k != "tone_pref"},
                         {k: v for k, v in before.items() if k != "tone_pref"})


OLD_CUSTOMERS = """CREATE TABLE customers (phone TEXT PRIMARY KEY, name TEXT, last_activity TEXT, last_date TEXT,
    last_group_size INTEGER, notes TEXT, updated_at TEXT NOT NULL)"""


class Migration(unittest.TestCase):
    def test_existing_database_keeps_rows(self):
        for suffix in ("", "-journal"):
            p = type(db.DB_PATH)(str(db.DB_PATH) + suffix)
            if p.exists():
                p.unlink()
        with closing(sqlite3.connect(db.DB_PATH)) as conn:
            conn.execute(OLD_CUSTOMERS)
            conn.execute(db.SCHEMA)
            conn.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?, ?)", [
                ("9876543210", "Asha", "rafting", "2026-12-12", 4, "n1", "2026-12-01T10:00:00"),
                ("9123456789", "Ravi", "camping", "2026-12-13", 2, "n2", "2026-12-02T10:00:00")])
            conn.execute("INSERT INTO enquiries (created_at, phone, activity, status, hold) "
                         "VALUES ('2026-12-01', '9876543210', 'rafting', 'confirmed_by_data', 4)")
            conn.commit()
        db.init_db()
        db.init_db()  # running it again changes nothing
        customers = db.list_customers()
        self.assertEqual(len(customers), 2)
        self.assertEqual({c["name"] for c in customers}, {"Asha", "Ravi"})
        self.assertTrue(all(c["tone_pref"] is None for c in customers))
        self.assertEqual(db.get_customer("9876543210")["notes"], "n1")
        self.assertEqual(len(db.list_enquiries()), 1)
        with closing(sqlite3.connect(db.DB_PATH)) as conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")


if __name__ == "__main__":
    unittest.main()
