# bucketlistt

An enquiry chat bot for resorts that offer activities, with a screen where the owner can review enquiries.

**Team 13, Round 2**

## What it is

bucketlistt is being built to answer customer questions about resort activities, check slots and rules, and save enquiries for the owner.

The demo uses a **fake resort** with 4 activities: rafting, kayaking, zipline and archery. Its prices, slots, limits and policies are made-up sample values, not real booking data or safety rules.

## Who it's for

- **Customers** asking about activities, slots, prices and limits
- **Resort owners** who need to see enquiries, what was promised and what needs a human

## What works

✓ = works, ◐ = partly, ✕ = not done

| Feature | Status |
| --- | --- |
| Chat bot answers customer questions | [✓ / ◐ / ✕] |
| Check available slots | [✓ / ◐ / ✕] |
| Check rules (age, weight, capacity) | [✓ / ◐ / ✕] |
| Save an enquiry | [✓ / ◐ / ✕] |
| Owner screen: list of enquiries | [✓ / ◐ / ✕] |
| Owner screen: what was promised | [✓ / ◐ / ✕] |
| Owner screen: what needs a human | [✓ / ◐ / ✕] |
| Live deployment | [✓ / ◐ / ✕] |

## What doesn't work yet

- [List known problems found during testing]

## Tech stack

- **App:** Streamlit
- **AI:** [name of the free LLM API]
- **Data:** `data/resort.json`

## Run it locally

```bash
git clone [repository URL]
cd [repository folder]
pip install -r requirements.txt
streamlit run [app file].py
```

The app needs an LLM API key. Keep it in Streamlit secrets (`.streamlit/secrets.toml` locally) and never commit it.

```toml
[KEY_NAME] = "your_key_here"
```

## Testing

`tests.md` holds 15 tricky questions with expected answers, such as age limits, full slots, a group growing from 6 to 9, refunds and weather cancellations.

**Result:** [number] of 15 passed.

## Project files

| Path | Contents |
| --- | --- |
| `data/resort.json` | Fake resort: activities, slots, prices, limits |
| `tests.md` | Test questions and results |
| `docs/interviews.md` | Interview notes |
| `docs/progress-deck.pdf` | 5-slide progress deck |
| `docs/status.md` | Status sheet |

## Links

- **Live app:** [URL]
- **Screen recording (2 min):** [URL]

## Team

| Name | Role |
| --- | --- |
| Manas | Lead developer |
| Samarth | Data and testing |
| Muskan | Bot testing, README, interview notes |
| Vedika | Progress deck, slides 1 to 3 |
| Piyusha | Progress deck, slides 4 and 5, status sheet |
