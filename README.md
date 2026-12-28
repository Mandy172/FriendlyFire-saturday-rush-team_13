# Bucketlistt Enquiry Desk

An adventure operator’s booking assistant. Customers ask about slots, Python checks the activity rules and capacity, and the owner makes the final call.

[See the demo screens](docs/images/README.md) · [Run locally](#run-locally) · [Tests](#tests-and-limits)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/profile/desk-dark.png">
  <img src="docs/profile/desk-light.png" width="100%" alt="Demo chat declining a rafting request for a 12-year-old, beside the owner's enquiry queue.">
</picture>

**The test that explains the design.** The scripted model accepted a 12-year-old for rafting. The demo operator’s minimum age was 14. The reply guard replaced the draft with the refusal above. [How the screenshots were captured](docs/images/README.md)

## How it works

- [Turn handling](enquiry/turn.py) records which tools ran and what they returned. [Rules](enquiry/rules.py) check age, weight and group size against [fictional operator data](data/resort.json).
- [Enquiry tools](enquiry/tools.py) recheck requests before holding places. A [SQLite write transaction](db/connection.py) keeps simultaneous requests from reading the same capacity before reserving.
- The [owner dashboard](owner_view.py) shows the reply and pending requests. An owner can [confirm a hold](docs/images/owner-confirm.png) or release it.

## Run locally

Use Python 3.12 from the repository root. The smoke check uses temporary demo data and needs no Gemini key.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python scripts/smoke_check.py
```

For interactive chat, copy the settings template, then edit the local copy to set your own Gemini API key and owner password. Keep the file out of Git.

```sh
cp -n .streamlit/secrets.toml.example .streamlit/secrets.toml
```

After saving the settings, run `streamlit run app.py`. Use fictional customer details only. Live model calls may consume quota.

## Tests and limits

Run `python -m unittest discover -s tests -t .` for the [automated suite](tests/). It uses a scripted model and temporary storage. The [live test log](docs/test-questions.md) records a full-slot failure. The subsequent fixes still need a live retest.

This is a hackathon demo. Customer numbers are unverified, so a person entering the same number can see a previous request. The hosted database can reset. Group sizes written in words and multiple ages in a conversation can confuse the guard. There is no payment or OTP flow. [Known limitations](docs/KNOWN_LIMITS.md)

## Team and license

Team 13, Friendly Fire, built this for The Next Bet × Bucketlistt Saturday Rush. Manas led development, restructuring and testing. Samarth worked on data, tests and voice. Muskan covered bot testing, documentation and interviews. Vedika and Piyusha prepared the progress deck, and Piyusha maintained the status sheet.

[MIT license](LICENSE) · Poppins fonts under the SIL Open Font License · [Changes](CHANGELOG.md)
