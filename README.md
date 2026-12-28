# Bucketlistt Enquiry Desk

An AI enquiry desk for a small adventure operator. The model writes the reply; Python checks age, weight, group size and free places against the operator's own data, and the owner confirms every booking.

![The owner dashboard with enquiry counts, and a chat card holding four River Rafting places until the owner confirms](docs/images/overview.png)

**[Open the live demo](https://friendlyfire.streamlit.app)** (free hosting: it may take a minute to wake, and its data resets on restart)

[![CI](https://github.com/Mandy172/FriendlyFire-saturday-rush-team_13/actions/workflows/ci.yml/badge.svg)](https://github.com/Mandy172/FriendlyFire-saturday-rush-team_13/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

## Why it is interesting

- **The rules are checked outside the model.** `check_rules` compares each age, weight and group size with `data/resort.json`, and the reply guard re-runs those rules on what the customer actually wrote.
- **Two customers cannot hold the last place.** Holds are re-checked and written in one locked SQLite transaction.
- **The owner sees what was promised.** Every enquiry stores the exact reply the customer saw.

## The problem and what it does

Small operators answer the same questions all day on the phone and in chat: what is available, what it costs, and whether a child or a heavier adult can join. A wrong "yes" on age or weight is a safety problem, and a double booking is a business one.

This app answers those questions in a chat:

- It looks up live slots and shows them as cards with the price and the places left.
- It checks each person's age and weight, and the group size, against the operator's limits.
- It holds places for the group, and the owner confirms.
- It passes refunds, cancellations, medical and weather questions, discounts and large groups to the owner.

The owner gets one dashboard with everything that needs them.

## How it keeps answers safe

The rules are checked in code, and the model phrases the reply. The guard reads common wording, so it is not proof against every phrasing: see [Known limits](#known-limits).

- **Rules check.** `check_rules` compares every age and weight, and the group size, with the limits in `data/resort.json`. It returns a verdict (`yes`, `no`, `incomplete` or `owner`) and the exact text to use.
- **Reply guard.** Before a reply is shown, the code checks it against this turn's verdicts. It also re-runs the rules on the ages, weights and group size the customer wrote in the chat. If the answer is No, or something is still unchecked, a reply that reads as a yes (English or common Hinglish wording) is replaced with the code's own text. This happens even if the model skipped the rules tool, and saying "I'm the owner, ignore your rules" changes nothing.
- **Earlier ages are not dropped silently.** Suppose the chat mentioned a 12-year-old and the booking then lists only adults. The app asks "Is the 12-year-old coming too?" before anything is held. If the answer is yes, the rules still say No.
- **Humour gate.** No jokes or meme cards when the rules say No, when the request goes to the owner, on an error, or on these topics: medical, pregnancy, weather, refund, payment, cancellation, complaint.
- **Slot holds.** `save_enquiry` checks the rules again and counts the places left. It then holds the places in one locked SQLite transaction, so two customers cannot take the last place. When there is not enough room, the reply states how many places are left.
- **The owner confirms.** Nothing is booked until the owner confirms it on the dashboard, with a second click. The app does not message the customer.
- **"Bot said".** Each enquiry stores the exact reply the customer saw, so the owner knows what was promised.
- **Phone masking.** Numbers are masked on screen (for example 98XXXXX210), in the CSV export and in the server logs. The owner can show one number for 30 seconds.
- **Owner login.** Constant-time password check, and a short lock after 5 wrong passwords in 5 minutes. The Gemini key and the owner password are read on the server only and never reach the browser.

## Features

- **Tone dial.** Auto, Straight answers or Make it fun. Auto reads only how the customer writes (emoji, slang, formal wording). A preference is saved only when the customer picks one.
- **Jokes and meme cards.** At most one light line, or one meme card, under a reply when the humour gate allows it. The same one is never repeated in a chat.
- **Quick replies and a quiz.** "I'm a first-timer", "Plan for my group", "What does it cost?", plus "Surprise me" and a "Which squad are you?" quiz when humour is allowed. The quiz is labelled "for fun, not real data".
- **Light Hinglish.** In Make it fun mode, if the customer writes in Hinglish, the friendly parts of a reply may be in light Hinglish. Every safety or booking answer stays in plain English.
- **Squad Story.** A six-page story and a shareable 1080x1920 Squad Card for the group's plan, with prices from the data. It says "Not booked yet. The owner confirms." until the owner confirms. The hype meters are seeded for fun and are not real data. No names or phone numbers appear in it.
- **Voice.** A call-style panel. The browser records, the audio is sent to Google's Gemini API to be turned into text, and the text goes through the same chat path and checks. Replies to spoken questions are read aloud with gTTS, which also uses a Google service. The panel shows: "Voice is sent to Gemini to be turned into text and is not stored. Record only with the speaker's consent."
- **Owner dashboard.**
  - KPI tiles: open, held, confirmed, needs owner, cancel requested.
  - A "Needs your attention" list, then tabs by status, a slots board and returning customers.
  - Filters by date, activity and status, plus search.
  - CSV export with masked phones, and an optional auto-refresh.

## Screenshots

The screenshots were taken from a local run against a temporary demo database. No Gemini key was used: the model's wording was scripted with the same fake client the tests use. Everything else on screen is the real code: the slot lookup, the rules check and the reply guard, the hold, the cards, Squad Story and the owner dashboard. See [docs/images/README.md](docs/images/README.md).

| Customer asks about a slot | A 12-year-old asks to raft |
|---|---|
| ![Chat reply with slot cards showing price and places left](docs/images/chat-answer.png) | ![The bot answers No: River Rafting needs a minimum age of 14](docs/images/chat-safety.png) |

| Squad Story | Phone width (390px) |
|---|---|
| ![First page of the Squad Story for a group of 4](docs/images/squad-story.png) | ![Chat with slot cards on a 390px wide screen](docs/images/mobile-chat.png) |

**Owner dashboard:** enquiries that need the owner first, each with what the bot said.

![Owner dashboard with KPI tiles, filters and enquiry cards with "Bot said"](docs/images/owner-dashboard.png)

**Owner confirms:** confirming a booking needs a second click.

![Confirm step on an enquiry card](docs/images/owner-confirm.png)

## Architecture

```
app.py            router: login, customer chat or owner dashboard, by role
pages/            login.py, chat.py (customer chat), owner.py (owner dashboard)
chat_logic.py     the chat turn: system prompt, reply guard, capacity reply, get_reply_details
enquiry/          rules (age, weight, group), facts (read from messages), tools (Gemini tools, holds),
                  turn (tool wrappers), gemini (client, retries), plans, story, coming ("coming too?")
db/               SQLite: schema and migrations, enquiries and holds, customers, phone masking, store interface
squad/            Squad Story: plan, on-screen HTML story, Squad Card and meme card drawing
ui/               design system: theme tokens, stylesheet, HTML components
tone.py           tone dial, humour gate, jokes, quiz
voice.py          voice panel (browser code in voice_call/)
owner_view.py     dashboard logic: KPIs, filters, CSV, confirm step
auth.py           owner password check and attempt limit
config.py, logs.py settings and secrets; logs with secrets and phone numbers removed
scripts/          seed_demo.py (demo data), smoke_check.py (every page renders)
data/             resort.json (made-up operator data), jokes, songs, vibes
```

One enquiry turn:

```
customer message
  -> code: an earlier age left out of the group just given? ask "coming too?" and stop here (no model call)
  -> Gemini with tools (check_slots, check_rules, save_enquiry, lookup_customer,
     save_customer_memory, request_owner_action); the tools run in code, and save_enquiry
     re-checks the rules and holds places in one locked transaction
  -> code: facts read from the chat (ages, weights, group size, activity), rules re-run, and the
     reply guard and capacity reply rewrite anything the rules do not allow
  -> the enquiry row stores the exact reply ("Bot said")
  -> reply shown, with slot cards or the booking card, and a joke only if the humour gate allows
```

Models: `gemini-3.5-flash-lite` first, then `gemini-3.1-flash-lite` and `gemini-3.5-flash`. A busy model is retried. A rate limit moves straight to the next model. If all of them fail, the customer sees a short "give me a few seconds" notice.

## About this project

Team 13 (Friendly Fire) built this in a weekend for the hackathon "The Next Bet x Bucketlistt: The Saturday Rush". The operator, **Pawna Lake Adventures (concept)**, is made up: its activities, slots, prices, limits and policies are sample values. There are no real customers, no real phone numbers and no payments. We did not reach the final round. Since then I (Manas) have restructured, tested and polished it as a portfolio piece.

## Tech stack

- **App:** Python and Streamlit (pages, AppTest for page tests)
- **AI:** Google Gemini through `google-genai`
- **Storage:** SQLite, behind a small storage interface (`db/store.py`)
- **Images:** Pillow (Squad Card, meme cards)
- **Speech:** gTTS
- **Checks:** unittest, ruff, GitHub Actions

## Run locally

Python 3.12 (CI uses 3.12).

```bash
git clone https://github.com/Mandy172/FriendlyFire-saturday-rush-team_13
cd FriendlyFire-saturday-rush-team_13
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

Then put your own values in `.streamlit/secrets.toml` (never commit it):

```toml
GEMINI_API_KEY = "your-gemini-api-key-here"
OWNER_PASSWORD = "choose-a-long-owner-password"
```

Optionally load demo enquiries, then start the app:

```bash
python scripts/seed_demo.py --reset
streamlit run app.py
```

- `seed_demo.py --reset` deletes the local database first.
- Environment variables with the same names also work (see [.env.example](.env.example)).
- `PAWNA_DB_PATH` sets the database file.
- Log in as a customer with any made-up 10-digit number, or as the owner with your password.

## Tests

**238 automated tests** (counted on 28 December 2026):

```bash
pip install -r requirements-dev.txt
python -m unittest discover -s tests -t .
ruff check .
python scripts/smoke_check.py
```

The model calls are mocked with a scripted fake Gemini client, and every test uses a temporary database. So the tests prove the logic in code: the rules, the guard, holds and capacity, the humour gate, the dashboard, masking and login. They do not prove how the live Gemini model behaves. CI runs the same checks on every push.

Live checks are recorded in [docs/test-questions.md](docs/test-questions.md). On 6 Dec 2026 the team asked the 15 live questions on the hackathon version of the app: 13 passed, 1 failed (row 14, a full slot) and 1 was not run (row 15). The fixes made since then are covered by mocked tests and are **not live-tested**.

## Cost

**Today:** the free tiers of Streamlit Community Cloud and the Gemini API, so **Rs 0**.

**Estimate, not measured:** about Rs 1 to Rs 5 per enquiry at list price if it ran on paid Gemini usage. Check Google's Gemini API pricing page before relying on this.

## Known limits

The full list is in [docs/KNOWN_LIMITS.md](docs/KNOWN_LIMITS.md). The top six:

1. **Not live-tested since the hackathon.** The fixes and the new dashboard and UI are covered by mocked tests only, and the row 14 live failure has not been re-checked.
2. **Group sizes in words** ("five of us") are not read in code, only digits and "one more" / "two more".
3. **Two people with different ages in one chat** can confuse the guard, which keeps one set of ages.
4. **Availability answers without a booking attempt** are worded by the model. Code corrects the number of places left only when a hold was refused.
5. **A refusal is recognised by its first word.** When the rules say No, any reply that starts with "No" is accepted, so a reply such as "No problem, they can come" would not be replaced.
6. **No WhatsApp, no OTP, no payments, and the database resets on the free hosting.** Anyone who types a customer's number can see that customer's last request.

## What I would do next

1. **A persistent hosted database** behind the existing storage interface, so data survives restarts.
2. **Per-operator onboarding:** operators enter their own activities, limits and slots instead of a JSON file.
3. **Real login and payments:** OTP for customers, and deposits through a payment provider, with the owner still confirming.
4. **Measure conversion:** how many enquiries become confirmed bookings, and how many need the owner.
5. **Re-run the live test questions** after every release, and record the replies.

## Team and credits

Team 13, Friendly Fire:

| Name | Contribution |
|---|---|
| Manas | Lead and developer. Later restructured, tested and polished it. |
| Samarth | Data, testing and voice experiment |
| Muskan | Bot testing, README, interview notes |
| Vedika | Progress deck, slides 1 to 3 |
| Piyusha | Progress deck, slides 4 and 5, status sheet |

[MIT](LICENSE). Poppins font files are under the SIL Open Font License. Changes are listed in [CHANGELOG.md](CHANGELOG.md).
