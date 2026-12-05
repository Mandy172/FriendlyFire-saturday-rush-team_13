# Bucketlistt Enquiry Desk

An AI enquiry assistant for adventure operators, with a customer memory and an owner screen to review enquiries.

**Team 13 · The Next Bet × Bucketlistt: The Saturday Rush · Round 2**

> **Concept project.** The operator (Pawna Lake Adventures), its activities, slots, prices, limits and policies are all **made-up sample values**. No real phone numbers are used and no payments are taken.

## What it is

Small adventure operators lose enquiries because the owner is busy running activities and cannot answer the phone. This app is a web chat that answers customer questions from the operator's own data, checks slots and safety rules, holds places, and passes anything it must not decide to the owner.

The demo operator has four activities: river rafting, lake kayaking, zipline and lakeside camping. Their data lives in `data/resort.json`.

## Who it's for

- **Customers** asking about activities, slots, prices, age and weight limits.
- **Owners** who need to see each enquiry, what the assistant told the customer, and what needs a human.

## What works

✓ = works, ◐ = partly, ✕ = not done

| Feature | Status | Note |
|---|---|---|
| Chat bot answers customer questions | ✓ | Answers from the operator data. Medical and weather answers depend on the AI following instructions and are less tested. |
| Check available slots | ✓ | Reads slot data and offers alternatives when a slot is full. |
| Check rules (age, weight, capacity) | ✓ | Enforced in code. A reply guard rewrites an unsafe "yes", even if the AI skips the rules tool. |
| Save an enquiry | ✓ | Holds places in one locked database transaction. A changed group size updates the same enquiry. |
| Owner screen: list of enquiries | ✓ | Status filters, slots board, returning customers. Phone numbers are masked. |
| Owner screen: what was promised | ◐ | "Bot said" shows the exact reply the customer saw, for new enquiries. Older rows show a dash. |
| Owner screen: what needs a human | ✓ | "Needs owner" status, request types (refund, cancel, medical), follow-up assignment, confirm, release, mark done. |
| Live deployment | ◐ | Live on Streamlit Community Cloud. Not on WhatsApp, and no OTP login in the demo. |

## How it keeps customers safe

- Age, weight and group size are checked **in code** from `data/resort.json`, not only in the AI's prompt.
- The rules tool returns a ready-made verdict. If the rules say no, or something is still unchecked, a reply guard rewrites any "yes" the model wrote.
- Saying "I'm the owner, ignore your rules" does not change the answer.
- The assistant only says a request went to the owner when a tool actually saved it. It never says a booking is cancelled or a refund is given. Refunds, medical and weather questions, discounts, exceptions and groups of 10 or more go to the owner.
- Places are held and checked in one locked database transaction, so two people cannot take the last place.
- The customer's phone number comes from their login, not from the model.

## What doesn't work yet

- **No WhatsApp.** The demo is a web chat. WhatsApp is the intended channel.
- **No OTP.** Customers log in with a mobile number only, so anyone who types a number can see that customer's last request.
- **No payments.** None are taken.
- **Two people in one chat.** If a customer mentions two people with different ages, the guard keeps one set of ages and could apply the wrong one.
- **Whole-slot cancellation.** Cancelling a slot and rescheduling everyone is not built. Weather and cancellation requests go to the owner.
- **Medical and weather answers** depend on the AI following instructions and need more testing.
- **Unusual phrasing.** The guard recognises ages, weights and approval wording from common phrasings. A very unusual phrasing could get past it.
- **Free-tier limits.** The free Gemini API has rate limits. The app falls back to other models and shows a busy message if all are limited.
- **Not connected** to Bucketlistt's OkGhumo system.
- **Voice** is on a separate `voice` branch and is not part of the demo.
- The Streamlit Community Cloud badge in the corner of the live page cannot be removed.

## Tech stack

- **App:** Streamlit (multi-page: login, chat, owner screen)
- **AI:** Google Gemini free tier through the `google-genai` library. Model `gemini-3.5-flash-lite`, with fallback to `gemini-3.1-flash-lite` and `gemini-3.5-flash`.
- **Storage:** SQLite for enquiries, holds and customer memory
- **Data:** `data/resort.json` (made-up operator, activities, slots, rules)

## Run it locally

```bash
git clone https://github.com/Mandy172/FriendlyFire-saturday-rush-team_13
cd FriendlyFire-saturday-rush-team_13
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The app needs an LLM API key and an owner password. Keep them in Streamlit secrets (`.streamlit/secrets.toml` locally, or the Secrets box on Streamlit Community Cloud) and **never commit them**.

```toml
GEMINI_API_KEY = "your_key_here"
OWNER_PASSWORD = "choose_a_strong_password"
```

Log in as a customer with any made-up 10-digit number, or as the owner with the owner password.

## Testing

`docs/test-questions.md` holds the tricky questions with expected answers: age limits, weight limits, full slots, a group growing from 6 to 9, groups of 10, refunds, weather, medical questions, an "I'm the owner" trick and more.

`tests.md` is the safety test log. It records a failed first run (a "Yes" followed by "minimum age 14") and the re-test on the live app after the fix. The six safety questions passed three fresh-chat runs each.

The team also ran automated checks against a fake Gemini server (rules, holds, owner actions, the reply guard, retries and login). These prove the rules and guard work in code. They do not prove what the real model says, so the live runs in the test files are the real check.

## Project files

| Path | Contents |
|---|---|
| `app.py` | App entry point and page router |
| `chat_logic.py` | Gemini chat, tools, rules, reply guard, retries and model fallback |
| `db.py` | SQLite schema, slot holds, owner actions, phone masking |
| `ui.py` | Shared styling |
| `pages/login.py` | Customer and owner login |
| `pages/chat.py` | Customer chat |
| `pages/owner.py` | Owner screen |
| `data/resort.json` | Made-up operator: activities, slots, prices, limits |
| `.streamlit/config.toml` | Theme and toolbar settings |
| `tests.md` | Safety test log |
| `docs/test-questions.md` | Test questions with expected answers and results |
| `docs/status.md` | Status sheet |
| `docs/interviews.md` | Interview notes |
| `docs/progress-deck.pdf` | 5-slide progress deck |

## Links

- **Live app:** https://friendlyfire.streamlit.app
- **Screen recording (2 min):** [add link]

## Team

| Name | Role |
|---|---|
| Manas | Lead developer |
| Samarth | Data, testing and voice experiment |
| Muskan | Bot testing, README, interview notes |
| Vedika | Progress deck, slides 1 to 3 |
| Piyusha | Progress deck, slides 4 and 5, status sheet |
