# Status sheet

Team 13 · Friendly Fire · Pawna Lake Adventures (concept)

Last updated: 6 December 2026, after the live run on the live app

The operator, slots, prices and limits are made-up concept data. This sheet copies the status table in the [README](../README.md). Live results for 6 Dec 2026 are in [`test-questions.md`](test-questions.md): 13 passed, 1 failed (row 14), 1 not run (row 15). Earlier live runs are in [`../tests.md`](../tests.md).

✓ = works, ◐ = partly, ✕ = not done

| Feature | Status | Note |
|---|---|---|
| Chat bot answers customer questions | ✓ | Answers from the operator data. Medical and weather answers depend on the AI following instructions; they were tested live on 6 Dec 2026 (rows 7 and 8 in `docs/test-questions.md` passed). |
| Check available slots | ◐ | Reads slot data and offers alternatives when a slot is full. The live full-slot question failed on 6 Dec 2026 (row 14 in `docs/test-questions.md`). |
| Check rules (age, weight, capacity) | ✓ | Enforced in code. A reply guard rewrites an unsafe "yes", even if the AI skips the rules tool. Known gaps are listed under Known limits in the README. |
| Save an enquiry | ✓ | Holds places in one locked database transaction. A changed group size updates the same enquiry. |
| Owner screen: list of enquiries | ✓ | Status filters, slots board, returning customers. Phone numbers are masked. |
| Owner screen: what was promised | ◐ | "Bot said" shows the exact reply the customer saw, for new enquiries. Older rows show a dash. |
| Owner screen: what needs a human | ✓ | "Needs owner" status, request types (refund, cancel, medical), follow-up assignment, confirm, release, mark done. |
| Tone dial and humour gate | ✓ | Tested live on real phones on 6 Dec 2026, and covered by mocked tests. |
| Memes and jokes | ✓ | Tested live on a real phone on 6 Dec 2026 (a joke and a meme image card were returned), and covered by mocked tests. |
| Squad Story | ✓ | Tested live on real phones on 6 Dec 2026, including sharing, and covered by mocked tests. Live question row 15 (book, then type "squad story") was not run. |
| Voice chat | ✓ | Tested live on real phones on 6 Dec 2026. Earlier runs in headless Chrome with recorded speech are in `tests.md`. |
| Live deployment | ◐ | Live on Streamlit Community Cloud. Not on WhatsApp, and no OTP login in the demo. |

"Not live-tested" means the feature is in the code and covered by mocked automated tests, but has not been checked on the live app with the real model. No feature in the table is marked this way now.
