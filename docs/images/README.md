# Screenshots

Taken on 7 December 2026 in headless Chrome, from the app running locally (`streamlit run app.py`).

- **Database:** a temporary file seeded with `scripts/seed_demo.py`, deleted afterwards. All names ("Demo", "Demo Customer B") and numbers (9000000001 and up, shown masked) are made up.
- **Secrets:** no Gemini key. Streamlit was pointed at an empty secrets file. The owner password was a throwaway value, set for that run only.
- **The model:** its wording was scripted with the same kind of fake client the tests use (`tests/_env.py`), built from the real tool results. Everything else is the real code: `check_slots`, `save_enquiry` and the hold, the reply guard, the slot and booking cards, Squad Story and the owner dashboard.
- **The safety reply:** for `chat-safety.png` the scripted draft was an unsafe "Sure, your 12-year-old can come rafting with you!". The "No" on screen is the reply guard's replacement, built in code from `data/resort.json`.

| File | What it shows | Width |
|---|---|---|
| `overview.png` | The owner dashboard and a held booking, composed from two captures taken on 28 December 2026 with the same setup | 1600 |
| `chat-answer.png` | "Rafting on Saturday for 4?" answered with slot cards (price, places left, full slots) | 1280 (cropped) |
| `chat-safety.png` | "Can my 12 year old do rafting?" answered No (minimum age 14) | 1280 (cropped) |
| `squad-story.png` | First page of the Squad Story after 4 places were held | 1280 (cropped) |
| `mobile-chat.png` | The slot answer on a phone | 390 (2x) |
| `owner-dashboard.png` | KPI tiles, filters, "Needs your attention" with "Bot said" | 1280 |
| `owner-confirm.png` | The confirm step on an enquiry card | 1280 |

## To retake them by hand

1. Start the app locally with your own key (see the main README), after `python scripts/seed_demo.py --reset`.
2. **chat-answer:** at 1280px wide, log in as a customer with a made-up number (for example 9000000011) and the name "Demo". Ask "Rafting on Saturday for 4?".
3. **chat-safety:** in a new chat, ask "Can my 12 year old do rafting?".
4. **squad-story:** in the first chat, give the group's ages and weights (for example "We are 4: ages 24, 25, 26 and 27, weights 58, 64, 70 and 76 kg"). Then press "Make my Squad Story".
5. **mobile-chat:** set the window (or device emulation) to 390px wide and repeat step 2.
6. **owner-dashboard and owner-confirm:** log out, log in as the owner, and capture the top of the dashboard. Then press "Confirm booking" on the first card and capture the confirm step.

Before adding a screenshot, check that it shows no key, no password and no real name or phone number.
