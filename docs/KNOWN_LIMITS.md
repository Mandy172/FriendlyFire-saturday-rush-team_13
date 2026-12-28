# Known limits

Pawna Lake Adventures (concept). Updated 7 December 2026.

Only what is still open. Each fix below is covered by mocked tests only and **has not been re-checked on the live app yet**.

## Fixed since the hackathon (mocked tests; live check still to do)

| Bug | Fix | Tests |
|---|---|---|
| "we're 5 friends, all around 20" sent to the owner as a group of 10 or more | A group size the customer only wrote as an age is replaced by the size they stated (`bind_stated_group_size`) | `tests/test_group_size_fix.py` |
| "we'll be 3, can we raft?" got a yes before the new person was checked | More group-size phrasings are read in code ("we'll be 3", "make it 4", "6 in total", "add one more person", "two more friends are coming", "plus one") | `tests/test_known_bugs.py`, `tests/test_group_claims.py` |
| Full slot or too few places: unclear answer | When `save_enquiry` refuses for lack of places and the reply does not state the number, the reply is replaced by code text with places left and slots that fit (`capacity_reply`) | `tests/test_known_bugs.py` |
| Same joke or meme card twice in a chat | Jokes rotate and skip lines already shown; one meme card per situation per chat | `tests/test_group_size_fix.py` |
| Weight asked again after places were held | A hold this turn replaces an earlier "incomplete" or "owner" check of the same activity. A "no" is never dropped. | `tests/test_known_bugs.py` |
| "11:00 AM" or "River Rafting" saved as open with nothing held | Activity names and times are normalised to the data's own values before the tools run (`normalise_tool_args`) | `tests/test_known_bugs.py` |
| An earlier "12-year-old" applied to a later group of two adults ("person 1 is 12") | "ages and weights 18 19 and 50 60" is read in code; an earlier age left out of a stated group gets "Is the 12-year-old coming too?" before anything is held, and a yes still gets No | `tests/test_preview_fixes.py` |
| Two Squad Story viewers on one page crashed the app (duplicate widget key) | One viewer at a time, and every viewer key carries the message index | `tests/test_preview_fixes.py` |
| Slot cards shown under a reply that had just held places | The booking card is shown instead | `tests/test_preview_fixes.py` |
| The sample slots were fixed to 12 and 13 December 2026, so the demo would run out of bookable slots | Slot dates roll forward by whole weeks when the data is read, so the earliest slot is the next upcoming Saturday or later; times, capacities and weekdays are unchanged, and `data/resort.json` is not edited (`enquiry/rolling.py`) | `tests/test_rolling_dates.py` |

## Still open

- **Group sizes in words.** "five of us", "a group of twelve" and "we'll be three" are not read in code. Only digits are, plus the small "one more" / "two more" additions. The model still passes a size to the tools, but the guard's own check does not see it.
- **Two people with different ages in one chat.** The guard keeps one set of ages, so it could apply the wrong one.
- **Unusual phrasing.** Ages, weights and approval wording are recognised from common phrasings. A very unusual phrasing could get past the guard.
- **Refusals are recognised by their first word.** When the rules say No, `guard_reply` accepts any reply that starts with "No", so "No problem, they can come" would not be replaced.
- **Approval words.** The guard knows English and common Hinglish approval words only.
- **Availability without a booking attempt.** The places-left answer is enforced in code only when `save_enquiry` refused for capacity. If the model only looks up slots (`check_slots`) and then describes availability wrongly, nothing in code corrects it.
- **Row 14 live failure.** The live full-slot test failed on 6 Dec 2026. The exact live reply and cause were not recorded, so it is not confirmed that the capacity fix covers what happened live.
- **Times and activities the normaliser cannot read** ("eleven", "the morning slot", a name that matches two activities) are passed through unchanged. A booking with such a time is still saved as open with nothing held.
- **A hold and an unchecked second activity.** If places are held for one activity and the reply also approves a second, unchecked activity, the guard still rewrites the reply. That is intended, but the customer may then be asked for details again.
- **Emoji on serious topics** are kept out by instructions to the model only, not by code.
- **Squad Story phrase matching.** Short messages (8 words or fewer) with "my story" open the story instead of reaching the assistant.
- **Database resets on Streamlit Community Cloud** on every redeploy, restart or sleep. Demo data has to be seeded again.
- **Platform badge and avatar** on the live page cannot be removed.
- **No WhatsApp, no OTP, no payments.** Anyone who types a customer's number can see that customer's last request.
