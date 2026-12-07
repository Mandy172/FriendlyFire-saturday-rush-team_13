"""The storage interface (db/store.py): the SQLite store satisfies it and behaves like the db functions."""
import inspect
import unittest

import db
from chat_logic import DATA
from db.store import SQLiteStore, Store, get_store
from tests import _env  # noqa: F401  (temp database)
from tests._env import reset_db


class StoreInterface(unittest.TestCase):
    def setUp(self):
        reset_db()

    def test_sqlite_store_implements_every_method(self):
        store = get_store()
        self.assertIsInstance(store, Store)
        self.assertIsInstance(store, SQLiteStore)
        members = [n for n, v in vars(Store).items() if callable(v) and not n.startswith("_")]
        for name in members:
            self.assertTrue(callable(getattr(store, name)), name)

    def test_signatures_match_the_db_functions(self):
        for name in ("insert_enquiry", "list_enquiries", "confirm_by_owner", "release", "upsert_customer"):
            want = [p for p in inspect.signature(getattr(Store, name)).parameters if p != "self"]
            have = list(inspect.signature(getattr(db, name)).parameters)
            self.assertTrue(set(want) <= set(have), (name, want, have))

    def test_round_trip_through_the_store(self):
        store = get_store()
        activity, slot = next((a, s) for a in DATA["activities"] for s in a["slots"]
                              if store.slot_availability(a["id"], s)["remaining"] >= 2)
        before = store.slot_availability(activity["id"], slot)["remaining"]
        rid = store.insert_enquiry("Asha Verma", "9876543210", activity["id"], slot["date"], slot["time"], 2,
                                   "Two places", "Held 2 places.", "confirmed_by_data", hold=2)
        self.assertEqual(store.list_enquiries()[0]["id"], rid)
        self.assertEqual(store.slot_availability(activity["id"], slot)["remaining"], before - 2)
        store.release(rid)
        self.assertEqual(store.slot_availability(activity["id"], slot)["remaining"], before)


if __name__ == "__main__":
    unittest.main()
