# Changelog

All notable changes to this project. Dates are from the git history. The operator is made up: Pawna Lake Adventures (concept).

## [Unreleased]

- Rolling slot dates: the sample slots move forward by whole weeks when the data is read, so the earliest is always the next upcoming Saturday or later (`enquiry/rolling.py`). `data/resort.json` is unchanged. The chat, the owner dashboard, Squad Story and the seed script all use the same dates. Tests run on a fixed today (`PAWNA_TODAY`).
- README rewritten as a portfolio README, with real screenshots in `docs/images/` (taken from a local run with a scripted model, see `docs/images/README.md`).
- Docs updated: test counts, live-test status (rows 14 and 15: recheck pending), the audit marked as a snapshot.
- Quieter test output (Streamlit runtime warnings set to ERROR in `tests/_env.py`).

## [1.0.0] (2026-12-07)

The portfolio version, built on the hackathon code: the package split, a new UI, the owner dashboard, fixes and tests. Covered by 229 mocked automated tests. **Not yet re-checked on the live app with the real model.**

### Fixed after the first preview deploy
- A stray symlink (`static/static`) that stopped the app starting on Streamlit Cloud. A test now fails on any committed symlink.
- A crash (duplicate widget key) when a second Squad Story opened while one was already open. One viewer at a time now, with per-message keys.
- An age from an earlier message applied to a later group of two adults. The app now reads "ages and weights 18 19 and 50 60" and asks "Is the 12-year-old coming too?" before holding anything. If the answer is yes, the rules still say No.
- Slot cards no longer show under a reply that held places; the booking card shows instead.

### Added
- **Owner dashboard:** KPI row, "Needs your attention" first, then tabs by status. Enquiry cards with ages and weights, a quoted "Bot said" block and a masked phone (reveal for 30 seconds). Confirm and Release ask for a second click and show a clear success message. Filters (date, activity, status), search, last-updated time, optional auto-refresh, and CSV export with masked phones.
- **Owner login:** constant-time password check, and a lock after 5 wrong passwords in 5 minutes.
- **Customer chat:**
  - a design system (cream, ink, red, gold; Poppins served locally; WCAG AA contrast);
  - a header with a CONCEPT badge, a typing indicator, and a friendly empty state;
  - slot cards with a places-left bar, and a booking card ("Held, owner confirms");
  - a "Give me a few seconds" notice when the model is rate-limited;
  - a page title and favicon.
- **Accessibility:** labels on Squad Story navigation and art, the hidden story pages kept out of the Tab order, frame titles, the voice panel's recording state and permission prompt, and a plain message when the mic is blocked.
- **Code quality:**
  - `config.py` (settings and secrets) and `logs.py` (structured logs with secrets and phone numbers removed);
  - `db/store.py` (storage interface);
  - `scripts/seed_demo.py` and `scripts/smoke_check.py`;
  - ruff and GitHub Actions CI;
  - `.env.example` and `.streamlit/secrets.toml.example`.
- `LICENSE` (MIT) and this changelog.
- Tests: 143 at the start of the polish work, 229 at 1.0.0.

### Changed
- Split the large modules into packages (`enquiry/`, `db/`, `ui/`, `squad/`). The old imports (`chat_logic`, `db`, `ui`, `squad_story`) still work.
- Type hints and docstrings on every public function.
- Quick-reply chips are hidden on serious topics (previously only the fun chips were).
- The login page states each role clearly, and its validation messages are clearer.
- Squad Story's small text has a 12px minimum and AA contrast.

### Fixed
- **Group sizes:** an age used as the group size, and group-size changes ("we'll be 3", "make it 4", "add one more person").
- **Capacity:** a full slot or too few places now get the real number of places left.
- **Holds:**
  - weight is no longer asked for again after places were held;
  - times and activity names that don't exactly match the data ("11:00 AM", "River Rafting") now hold places.
- **Jokes:** the same joke or meme card no longer repeats in one chat.
- **Styling:** two CSS selectors that stopped matching in Streamlit 1.68 (chat column width, tone selector state).

## [hackathon-final] (2026-12-06)

The version presented in Round 2 and deployed to the live app.

- Fun layer: quick replies, a for-fun quiz, Hinglish, and a payment topic in the humour gate.
- Squad Story v2: a six-page HTML story, hype meters, a squad anthem, share buttons, and a persistent button. Typing "squad story" is handled in code.
- A call-style voice panel: the browser records, Gemini transcribes, gTTS reads replies aloud.
- Tone dial and humour gate.
- Docs: test questions, status sheet, and the live run on 6 Dec 2026 (13 passed, 1 failed, 1 not run).

## 2026-12-05

- Rule verdicts enforced in code, plus a reply guard for unchecked "yes" replies (including ages from earlier messages).
- A 429 rate limit skips to the next model.
- Phone numbers masked on screen. Owner screen with plain labels and readable dates.
- Login roles, a UI matched to the deck, concept notes, and a safety test log with a live re-test.
