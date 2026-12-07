"""Owner dashboard: filters and search, phone masking (cards and CSV), the confirmation step before Confirm /
Release, and the owner login (constant-time check, attempt limit). Booking logic is unchanged and not retested here."""
import csv
import io
import unittest

import auth
import db
import owner_view as view
from chat_logic import DATA
from tests import _env  # noqa: F401  (temp database)
from tests._env import ROOT, reset_db

ACT = DATA["activities"][0]
SLOT = ACT["slots"][0]
PHONE_A, PHONE_B = "9876543210", "9123456780"  # made-up numbers


def add(status, phone=PHONE_A, name="Asha Verma", activity=None, date=None, time=None, group=4, hold=0,
        promised="Held 4 places.", request_kind=None):
    rid = db.insert_enquiry(name, phone, activity or ACT["id"], date or SLOT["date"], time or SLOT["time"], group,
                            "Asked about a slot", promised, status, hold=hold, request_kind=request_kind)
    return rid


def rows():
    return db.list_enquiries()


class Filters(unittest.TestCase):
    def setUp(self):
        reset_db()
        self.a = add("confirmed_by_data", hold=4)
        self.b = add("needs_owner", phone=PHONE_B, name="Ravi Kumar", date="2026-12-19", promised="Asked the owner.")
        self.c = add("open", activity="general", date=None, time=None, promised="Will check.")

    def ids(self, **kw):
        return {r["id"] for r in view.filter_rows(rows(), **kw)}

    def test_empty_filters_match_everything(self):
        self.assertEqual(self.ids(), {self.a, self.b, self.c})

    def test_date_activity_status(self):
        self.assertEqual(self.ids(date="2026-12-19"), {self.b})
        self.assertEqual(self.ids(activity="general"), {self.c})
        self.assertEqual(self.ids(statuses=["confirmed_by_data", "open"]), {self.a, self.c})
        self.assertEqual(self.ids(date=SLOT["date"], statuses=["needs_owner"]), set())

    def test_search_all_words_any_case(self):
        self.assertEqual(self.ids(query="ravi"), {self.b})
        self.assertEqual(self.ids(query="ASKED owner"), {self.b})
        self.assertEqual(self.ids(query=f"#{self.c}"), {self.c})
        self.assertEqual(self.ids(query="ravi will"), set())
        self.assertEqual(self.ids(query=ACT["name"].split()[0], names={ACT["id"]: ACT["name"]}), {self.a, self.b})

    def test_search_does_not_match_hidden_phone_digits(self):
        # Only the last 3 digits (shown in the masked number) are searchable, not the hidden middle.
        self.assertEqual(self.ids(query="210"), {self.a, self.c})
        self.assertEqual(self.ids(query="76543"), set())

    def test_kpis_and_attention(self):
        cancel = add("needs_owner", request_kind="cancel", hold=4)
        k = view.kpis(rows())
        self.assertEqual(k, {"open": 1, "held": 1, "confirmed": 0, "needs_owner": 1, "cancel_requested": 1})
        self.assertEqual([r["id"] for r in view.needs_attention(rows())], [self.b, cancel])
        self.assertEqual({r["id"] for r in view.in_tab(rows(), None)}, {self.a, self.b, self.c, cancel})


class Masking(unittest.TestCase):
    def setUp(self):
        reset_db()
        self.a = add("confirmed_by_data", hold=4)

    def test_csv_masks_every_phone(self):
        data = view.csv_bytes(rows()).decode()
        self.assertNotIn(PHONE_A, data)
        row = next(csv.DictReader(io.StringIO(data)))
        self.assertEqual(row["phone"], "98XXXXX210")
        self.assertEqual(row["id"], str(self.a))

    def test_reveal_then_auto_hide(self):
        state, r = {}, rows()[0]
        self.assertEqual(view.shown_phone(state, r, now=1000), "98XXXXX210")
        view.reveal(state, r["id"], now=1000)
        self.assertEqual(view.shown_phone(state, r, now=1000 + view.REVEAL_SECONDS - 1), PHONE_A)
        self.assertEqual(view.shown_phone(state, r, now=1000 + view.REVEAL_SECONDS), "98XXXXX210")
        self.assertFalse(view.is_revealed(state, r["id"], now=1000))  # stays hidden once expired


class ConfirmationStep(unittest.TestCase):
    def test_take_needs_matching_ask(self):
        state = {}
        self.assertFalse(view.take(state, 1, "confirm"))          # no first click
        view.ask(state, 1, "confirm")
        self.assertFalse(view.take(state, 2, "confirm"))          # other enquiry
        self.assertFalse(view.take(state, 1, "release"))          # other action
        self.assertTrue(view.take(state, 1, "confirm"))
        self.assertFalse(view.take(state, 1, "confirm"))          # used once
        view.ask(state, 1, "release")
        view.cancel(state)
        self.assertFalse(view.take(state, 1, "release"))
        with self.assertRaises(ValueError):
            view.ask(state, 1, "delete")


def owner_app():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "pages" / "owner.py"), default_timeout=60)
    at.session_state["role"] = "owner"
    return at


def page_text(at):
    parts = [e.value for e in at.markdown] + [e.value for e in at.caption] + [e.value for e in at.info]
    parts += [e.proto.body for e in at.get("html")]
    return "\n".join(str(p) for p in parts)


class Page(unittest.TestCase):
    def setUp(self):
        reset_db()

    def test_login_required(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(ROOT / "pages" / "owner.py"), default_timeout=60).run()
        self.assertEqual(at.error[0].value, "Owner login required.")

    def test_empty_state(self):
        at = owner_app().run()
        self.assertFalse(at.exception)
        self.assertIn("No enquiries yet", page_text(at))
        self.assertIn("Nothing needs you right now.", page_text(at))
        self.assertEqual([m.value for m in at.metric], ["0"] * 5)

    def test_card_shows_masked_phone_quote_and_people(self):
        rid = add("confirmed_by_data", hold=4)
        db.set_people(rid, [12, 34], [40, 72.5])
        at = owner_app().run()
        text = page_text(at)
        self.assertNotIn(PHONE_A, text)
        self.assertIn("98XXXXX210", text)
        self.assertIn('<span class="who">Bot said</span>Held 4 places.', text)
        self.assertIn("<b>12, 34</b>", text)
        self.assertIn("<b>40 kg, 72.5 kg</b>", text)
        at.button(key=f"reveal-taball-{rid}").click().run()
        self.assertIn(PHONE_A, page_text(at))

    def test_confirm_needs_second_click_then_success(self):
        rid = add("confirmed_by_data", hold=4)
        at = owner_app().run()
        at.button(key=f"confirm-taball-{rid}").click().run()
        self.assertEqual(db.list_enquiries()[0]["status"], "confirmed_by_data")  # nothing changed yet
        self.assertIn("Confirm booking #", page_text(at))
        at.button(key=f"no-taball-{rid}").click().run()                          # cancel
        self.assertEqual(db.list_enquiries()[0]["status"], "confirmed_by_data")
        at.button(key=f"confirm-taball-{rid}").click().run()
        at.button(key=f"yes-confirm-taball-{rid}").click().run()
        self.assertEqual(db.list_enquiries()[0]["status"], "confirmed_by_owner")
        self.assertIn(f"Booking #{rid} confirmed.", at.success[0].value)

    def test_release_needs_second_click(self):
        rid = add("confirmed_by_data", hold=4)
        at = owner_app().run()
        at.button(key=f"release-taball-{rid}").click().run()
        self.assertEqual(db.list_enquiries()[0]["status"], "confirmed_by_data")
        at.button(key=f"yes-release-taball-{rid}").click().run()
        self.assertEqual(db.list_enquiries()[0]["status"], "released")
        self.assertIn("Places released", at.success[0].value)

    def test_filters_on_page(self):
        add("confirmed_by_data", hold=4)
        add("open", phone=PHONE_B, name="Ravi Kumar", activity="general", date=None, time=None)
        at = owner_app().run()
        self.assertIn("Showing 2 of 2 enquiries", page_text(at))
        at.text_input(key="f_query").input("ravi").run()
        self.assertIn("Showing 1 of 2 enquiries (filtered)", page_text(at))


class OwnerLogin(unittest.TestCase):
    def test_password_check(self):
        self.assertTrue(auth.password_matches("s3cret-pass", "s3cret-pass"))
        self.assertFalse(auth.password_matches("s3cret-pas", "s3cret-pass"))
        self.assertFalse(auth.password_matches("", ""))
        self.assertFalse(auth.password_matches(None, "x"))

    def test_lock_after_max_failures_then_unlock(self):
        lim = auth.AttemptLimiter(max_failures=3, window=60)
        keys = ["session:a"]
        for i in range(3):
            self.assertEqual(lim.locked_for(keys, now=100 + i), 0)
            lim.fail(keys, now=100 + i)
        self.assertGreater(lim.locked_for(keys, now=103), 0)
        self.assertEqual(lim.remaining(keys, now=103), 0)
        self.assertEqual(lim.locked_for(["session:b"], now=103), 0)  # other sessions unaffected
        self.assertEqual(lim.locked_for(keys, now=161), 0)             # window passed
        lim.fail(keys, now=200)
        lim.succeed(keys)
        self.assertEqual(lim.remaining(keys, now=200), 3)

    def login_app(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(ROOT / "pages" / "login.py"), default_timeout=60)
        at.secrets["OWNER_PASSWORD"] = "test-owner-pass"
        return at

    def test_wrong_password_counts_and_never_shown(self):
        auth.LIMITER._failures.clear()
        at = self.login_app().run()
        for _ in range(auth.MAX_FAILURES):
            at.text_input[-1].input("wrong-guess-123")
            at.button[-1].click().run()
        texts = " ".join(e.value for e in at.error)
        self.assertIn("Login is locked", texts)
        self.assertNotIn("wrong-guess-123", texts)
        self.assertNotIn("test-owner-pass", texts)
        at.run()
        self.assertIn("Too many wrong passwords", at.error[0].value)
        self.assertNotEqual(at.session_state["role"] if "role" in at.session_state else None, "owner")
        auth.LIMITER._failures.clear()

    def test_right_password_logs_in(self):
        auth.LIMITER._failures.clear()
        at = self.login_app().run()
        at.text_input[-1].input("test-owner-pass")
        at.button[-1].click().run()
        self.assertEqual(at.session_state["role"], "owner")


if __name__ == "__main__":
    unittest.main()
