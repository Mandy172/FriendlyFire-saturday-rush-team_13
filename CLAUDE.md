# CLAUDE.md

Rules for all work in this repository.

## What this is

A portfolio project: an AI enquiry desk for a made-up adventure operator, **Pawna Lake Adventures (concept)**. Built with Streamlit, Google Gemini (`google-genai`) and SQLite. Operator data lives in `data/resort.json`.

Layout: `pages/` (Streamlit pages), `chat_logic.py` (chat turn and reply guard; re-exports `enquiry/`), `enquiry/` (rules, facts, tools, Gemini), `db/` (SQLite), `ui/` (design system), `squad/` (Squad Story), `tone.py` (tone dial, humour gate), `voice.py`.

## Safety rules

- Never change the behaviour of `check_rules`, the reply guard (`guard_reply` and its word lists), slot holds (`save_enquiry`, the hold logic in `db/enquiries.py`) or the humour gate (`tone.humour_gate`) without first writing a test that fails, then making it pass.
- All tests must stay green. Run them with `venv/bin/python -m unittest discover -s tests -t .` and lint with `venv/bin/ruff check .`. Model calls in tests are mocked (`tests/_env.py`).
- Never weaken safety. A change to the guard or the gate may only make it stricter.
- Do not edit `data/resort.json` unless the user asks.
- Do not read `.streamlit/secrets.toml` or `.env`, and never print a password or API key.

## Secrets and files

- Never commit secrets, `.env`, `*.db` or `.DS_Store`. Do not create symlinks (a test fails on any committed symlink).
- Never put an API key in the front end (HTML, JS, CSS or anything sent to the browser). Keys are read only on the server, through `config.py` (`st.secrets`, then the environment).

## Concept labelling

- Everything imagined is labelled a concept: the operator, its activities, slots, prices and policies.
- No real phone numbers, no payments, no named real people. Use made-up 10-digit numbers in tests and examples.

## How to work

After each phase:

1. Run the full test suite.
2. Report the test count.
3. List the changed files.
4. Stop and wait for the next instruction.
