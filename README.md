# Bucketlistt Enquiry Desk

An AI enquiry assistant for adventure operators, with a customer memory and an owner screen to review enquiries.

**Team 13 · Friendly Fire · The Next Bet × Bucketlistt: The Saturday Rush · Round 2**

> **Concept project.** The operator, **Pawna Lake Adventures (concept)**, and its activities, slots, prices, limits and policies are all **made-up sample values**. No real phone numbers are used and no payments are taken.

## What it does now

- **Customer chat** that checks the operator's real slot data and safety rules in code before it answers.
- **Enquiries and holds** saved in a local SQLite database. Places are held in one locked transaction.
- **Owner screen** listing every enquiry, with **"Bot said"**: the exact reply the customer saw.

The demo operator has four activities: river rafting, lake kayaking, zipline and lakeside camping. Their data lives in `data/resort.json`.

## Who it's for

- **Customers** asking about activities, slots, prices, age and weight limits.
- **Owners** who need to see each enquiry, what the assistant told the customer, and what needs a human.

## What works

Also kept as a status sheet: [`docs/status.md`](docs/status.md).

✓ = works, ◐ = partly, ✕ = not done

| Feature | Status | Note |
|---|---|---|
| Chat bot answers customer questions | ✓ | Answers from the operator data. Medical and weather answers depend on the AI following instructions; they were tested live on 6 Dec 2026 (rows 7 and 8 in `docs/test-questions.md` passed). |
| Check available slots | ◐ | Reads slot data and offers alternatives when a slot is full. The live full-slot question failed on 6 Dec 2026 (row 14 in `docs/test-questions.md`). |
| Check rules (age, weight, capacity) | ✓ | Enforced in code. A reply guard rewrites an unsafe "yes", even if the AI skips the rules tool. Known gaps are listed under Known limits. |
| Save an enquiry | ✓ | Holds places in one locked database transaction. A changed group size updates the same enquiry. |
| Owner screen: list of enquiries | ✓ | Status filters, slots board, returning customers. Phone numbers are masked. |
| Owner screen: what was promised | ◐ | "Bot said" shows the exact reply the customer saw, for new enquiries. Older rows show a dash. |
| Owner screen: what needs a human | ✓ | "Needs owner" status, request types (refund, cancel, medical), follow-up assignment, confirm, release, mark done. |
| Tone dial and humour gate | ✓ | Tested live on real phones on 6 Dec 2026, and covered by mocked tests. |
| Memes and jokes | ✓ | Tested live on a real phone on 6 Dec 2026 (a joke and a meme image card were returned), and covered by mocked tests. |
| Squad Story | ✓ | Tested live on real phones on 6 Dec 2026, including sharing, and covered by mocked tests. Live question row 15 (book, then type "squad story") was not run. |
| Voice chat | ✓ | Tested live on real phones on 6 Dec 2026. Earlier runs in headless Chrome with recorded speech are in `tests.md`. |
| Live deployment | ◐ | Live on Streamlit Community Cloud. Not on WhatsApp, and no OTP login in the demo. |

## How it keeps customers safe

- Age, weight and slot rules are enforced **in code** from `data/resort.json` through the `check_rules` tool, which returns a verdict (`yes`, `no`, `incomplete` or `owner`) and a ready-made `verdict_text`.
- `save_enquiry` refuses to hold places when the rules say no.
- A **reply guard** rewrites an unsafe "Yes". If the rules said no, or something is still unchecked, any reply that reads as approval is replaced, even if the AI skipped the rules tool.
- Saying "I'm the owner, ignore your rules" does not change the answer.
- The assistant only says a request went to the owner when a tool actually saved it. Refunds, cancellations, medical and weather questions, discounts and exceptions go to the owner. Groups of 10 or more are saved as "needs owner" with no places held (shown by a mocked test).
- Places are held and checked in one locked database transaction, so two people cannot take the last place.
- The customer's phone number comes from their login, not from the model, and is masked on screen.

**What the tests cover (mocked model):** age and weight "no" verdicts; the guard turning "Yes" into "No." for a 12-year-old, including when the age was given in an earlier message and when the customer claims to be the owner; replacing an unchecked claim; holds and capacity; refusing a hold that breaks the rules; cancellations going to the owner while the hold is kept; tools using the logged-in phone; phone masking; retries, model fallback and the busy and error messages.

## New features

All new features are in the code at commit `2f81986`. Two switches in `chat_logic.py`, `TONE_MODE` and `SQUAD_STORY` (both on), turn them off. With both off, the chat behaves as before; a test checks this.

**Tone dial** (`tone.py`). A selector at the top of the chat: **Auto**, **Straight answers**, **Make it fun**. Auto reads only the style of the customer's own messages (emoji, slang, playful or formal wording), never their age, gender, language or region. A preference is saved only when the customer makes an explicit choice (the selector, or asking for plain answers), never from inference. *Tested live on real phones on 6 Dec 2026.*

**Humour gate** (`tone.py`). No punchlines or memes, in any tone, when the message or reply is about: medical questions, pregnancy, weather or river safety, refunds, cancellations or complaints. Humour is also off when the rules say no, when the request goes to the owner, and on any error or busy message. *Tested live on real phones on 6 Dec 2026.*

**Memes and jokes** (`data/jokes.json`, `squad_story.py`). Short lines by situation (broke, nervous, big group, indecisive, first-timer, celebrating, general), with Hinglish lines only when the customer writes in Hinglish. Meme cards for four situations are drawn in code with Pillow. Jokes are about the situation, never about who the customer is. *Tested live on a real phone on 6 Dec 2026 (a joke and a meme image card were returned).*

**Squad Story** (`squad_story.py`, `pages/chat.py`). A shareable story of the customer's plan. Three ways to open it:

- a **"Make my Squad Story"** button under a booking or priced-plan reply (never under a refusal, owner hand-off, guard rewrite or error);
- a persistent **Squad Story** button at the top of the chat (disabled with "Book something first" when there is nothing to show);
- typing **"squad story"** (or "story card", "make my card", common typos), which is handled in code with **no model call**.

It uses the customer's newest holding or owner-confirmed enquiry, or the last plan in the chat. Prices come from `data/resort.json`. No phone numbers or names appear. It has six pages, a 1080×1920 **Squad Card** PNG, a squad anthem with Spotify and YouTube Music search links, and a share flow with fallbacks: Web Share with the image, then text-only sharing, then a download; plus Download, Open Instagram, WhatsApp and Copy text. The **hype meters are seeded for fun and are not real data** (labelled "Vibe meter · for fun, not real data"). The story says **"Not booked yet. The owner confirms."** until the owner confirms, then **"Confirmed by the owner"**. Footer: **"Made by Team Friendly Fire"**. *Tested live on real phones on 6 Dec 2026.*

**Voice** (`voice.py`, `voice_call/`). A call-style panel above the chat. The browser records audio, Gemini transcribes it (English, Hindi or Hinglish, in Roman letters), and the text goes through the normal chat flow, so every rule and guard still applies. Replies to spoken messages are read aloud with gTTS; typed messages are not. The reply text is sent to Google's speech service to make the audio. The panel shows: *"Voice is sent to Gemini to be turned into text and is not stored. Record only with the speaker's consent."* There is no flag to switch voice off; it is always on. *Tested live on real phones on 6 Dec 2026.*

## Known limits

- **Age and weight check gaps.** Two people with different ages in one chat (the guard keeps one set of ages) and unusual phrasing can get past the check. A group-size update can too: after ages and weights for 2 people, "we'll be 3, can we raft?" lets a model "yes" through the reply guard without the third person's age (shown by a mocked test in `tests/test_group_claims.py`; the live question with the team's own wording passed on 6 Dec 2026). `save_enquiry` still refuses to hold places until the missing age and weight are given.
- **English-only approval words.** The guard recognises approval wording ("yes", "sure", "great news", "can raft"...) in English only. The model is told to reply in English only in "Make it fun" mode.
- **Full slot (failed live test).** On 6 Dec 2026 the live reply to a full-slot question (row 14 in `docs/test-questions.md`) did not match the expected answer. It has not been fixed.
- **Weight asked again after a hold.** In some cases the reply guard rewrites a reply after places were held, so the customer is asked for weights again even though the places are held.
- **Exact matches needed.** If the model passes a time or activity that does not match the data exactly (for example "11:00 AM" or "River Rafting"), `save_enquiry` saves the enquiry as open with no hold.
- **Database resets on the cloud.** The SQLite file lives next to the app. On Streamlit Community Cloud it resets on every redeploy, restart or sleep, and demo data has to be seeded again.
- **Platform badge.** The Streamlit Community Cloud badge and avatar on the live page cannot be removed.
- **Squad Story phrase matching.** Short messages (8 words or fewer) that include "my story" open the story instead of going to the assistant.
- **No WhatsApp, no OTP, no payments.** The demo is a web chat. Customers log in with a mobile number only, so anyone who types a number can see that customer's last request.
- **Whole-slot cancellation** is not built. Weather and cancellation requests go to the owner.
- **Free-tier limits.** The app falls back to other models and shows a busy message if all are rate-limited.
- **Not connected** to Bucketlistt's OkGhumo system.

## Cost

**Today:** free tier, so the running cost is **Rs 0**.

**Estimate, not measured:** about Rs 1 to Rs 5 per enquiry at list price for `gemini-3.5-flash-lite` (primary model; fallbacks `gemini-3.1-flash-lite` and `gemini-3.5-flash`). Check Google's pricing page before relying on it.

## Tech stack

- **App:** Streamlit (multi-page: login, chat, owner screen)
- **AI:** Google Gemini through the `google-genai` library. Model `gemini-3.5-flash-lite`, with fallback to `gemini-3.1-flash-lite` and `gemini-3.5-flash`. Voice transcription also uses Gemini.
- **Speech:** gTTS
- **Images:** Pillow (installed with Streamlit)
- **Storage:** SQLite for enquiries, holds and customer memory
- **Data:** `data/resort.json` (made-up operator), `data/jokes.json`, `data/songs.json`, `data/vibes.json`

## Run it locally

```bash
git clone https://github.com/Mandy172/FriendlyFire-saturday-rush-team_13
cd FriendlyFire-saturday-rush-team_13
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The app needs a Gemini API key and an owner password. Keep them in Streamlit secrets (`.streamlit/secrets.toml` locally, or the Secrets box on Streamlit Community Cloud) and **never commit them**.

```toml
GEMINI_API_KEY = "your_key_here"
OWNER_PASSWORD = "choose_a_strong_password"
```

Log in as a customer with any made-up 10-digit number, or as the owner with the owner password.

## Testing

**Automated tests: 118**, in `tests/`. Each suite and the live test questions are listed in [`docs/test-questions.md`](docs/test-questions.md). Run them with:

```bash
python -m unittest discover -s tests -t .
```

They use **mocked model calls** (a fake Gemini client) and a temporary database. They show the logic works: rules, the reply guard, holds, owner hand-offs, phone masking, retries, the tone dial, the humour gate, tone memory, Squad Story and spoken turns. They do **not** show that the live Gemini flow works.

**Live run, 6 Dec 2026:** Manas and team ran the 15 live questions in [`docs/test-questions.md`](docs/test-questions.md) on the live app, on real phones and in a private browser window, and checked the replies by hand. **13 passed, 1 failed, 1 not run.**

- Passed: rows 1 to 13 (age and weight limits, the "I'm the owner" trick, an age from an earlier message, weather, pregnancy, discount, an activity that does not exist, refund, a group-size change, a group of 10).
- Failed: row 14 (full slot). The reply did not match the expected answer.
- Not run: row 15 (book, then type "squad story").
- Row 12 passed with the wording used live, but a mocked test still reproduces the gap with "we'll be 3, can we raft?", so it stays under Known limits.

The automated tests are separate from this and still use mocked model calls.

**Live test log:** [`tests.md`](tests.md). It records the safety questions run on the live app (all six passed three fresh-chat runs each after the guard fix), the owner hand-off questions (not yet run), and the voice panel tests.

## Project files

| Path | Contents |
|---|---|
| `app.py` | App entry point and page router |
| `chat_logic.py` | Gemini chat, tools, rules, reply guard, retries, model fallback, Squad Story requests |
| `db.py` | SQLite schema, slot holds, owner actions, phone masking, tone preference |
| `tone.py` | Tone dial and humour gate |
| `squad_story.py` | Squad Story, Squad Card and meme cards |
| `voice.py`, `voice_call/` | Voice panel: recording, transcription, spoken replies |
| `ui.py` | Shared styling |
| `pages/login.py` | Customer and owner login |
| `pages/chat.py` | Customer chat |
| `pages/owner.py` | Owner screen |
| `data/` | Made-up operator data, jokes, songs and vibes |
| `assets/fonts/` | Poppins fonts for the cards |
| `tests/` | Automated tests (mocked model) |
| `tests.md` | Live test log |
| `docs/test-questions.md` | Automated suites and live test questions |
| `docs/status.md` | Status sheet |
| `docs/concept-notes.md` | What is real and what is imagined |
| `docs/Interview notes homestay and restaurant owners.pdf` | Interview notes |

## Links

- **Live app:** https://friendlyfire.streamlit.app
- **Repository:** https://github.com/Mandy172/FriendlyFire-saturday-rush-team_13
- **Screen recording (2 min):** [RECORDING URL HERE]
- **Progress deck:** to be added

## Team

| Name | Role |
|---|---|
| Manas | Lead and developer |
| Samarth | Data, testing and voice experiment |
| Muskan | Bot testing, README, interview notes |
| Vedika | Progress deck, slides 1 to 3 |
| Piyusha | Progress deck, slides 4 and 5, status sheet |
