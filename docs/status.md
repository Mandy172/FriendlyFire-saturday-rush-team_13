# Status sheet

Team 13 · Friendly Fire · Pawna Lake Adventures (concept)

Last updated: 7 December 2026. The live results below are from the run on 6 December 2026, on the hackathon version of the app.

The operator, slots, prices and limits are made-up concept data. The live app now runs the polished version described in the [README](../README.md). The changes made since 6 Dec 2026 (owner dashboard, slot and booking cards, the capacity reply, group-size and "coming too?" fixes) are covered by 229 mocked automated tests and are **not live-tested**. Live results for 6 Dec 2026 are in [`test-questions.md`](test-questions.md): 13 passed, 1 failed (row 14), 1 not run (row 15). Earlier live runs are in [`../tests.md`](../tests.md).

✓ = works, ◐ = partly, ✕ = not done

| Feature | Status | Note |
|---|---|---|
| Chat bot answers customer questions | ✓ | Answers from the operator data. Medical and weather answers depend on the AI following instructions; they were tested live on 6 Dec 2026 (rows 7 and 8 in `docs/test-questions.md` passed). |
| Check available slots | ◐ | Reads slot data and offers alternatives when a slot is full. The live full-slot question failed on 6 Dec 2026 (row 14 in `docs/test-questions.md`). A capacity fix has been added since, covered by mocked tests; recheck pending. |
| Check rules (age, weight, capacity) | ✓ | Enforced in code. A reply guard rewrites an unsafe "yes", even if the AI skips the rules tool. Known gaps are listed under Known limits in the README. |
| Save an enquiry | ✓ | Holds places in one locked database transaction. A changed group size updates the same enquiry. |
| Owner screen: list of enquiries | ✓ | Rebuilt as a dashboard after the hackathon: KPI tiles, "Needs your attention", tabs by status, filters, search, CSV export with masked phones, slots board, returning customers. The dashboard is not live-tested. |
| Owner screen: what was promised | ◐ | "Bot said" shows the exact reply the customer saw, for new enquiries. Older rows show a dash. |
| Owner screen: what needs a human | ✓ | "Needs owner" status, request types (refund, cancel, medical), follow-up assignment, confirm, release, mark done. |
| Tone dial and humour gate | ✓ | Tested live on real phones on 6 Dec 2026, and covered by mocked tests. |
| Memes and jokes | ✓ | Tested live on a real phone on 6 Dec 2026 (a joke and a meme image card were returned), and covered by mocked tests. |
| Squad Story | ✓ | Tested live on real phones on 6 Dec 2026, including sharing, and covered by mocked tests. Live question row 15 (book, then type "squad story") was not run. |
| Voice chat | ✓ | Tested live on real phones on 6 Dec 2026. Earlier runs in headless Chrome with recorded speech are in `tests.md`. |
| Live deployment | ◐ | Live on Streamlit Community Cloud. Not on WhatsApp, and no OTP login in the demo. |

"Not live-tested" means the feature is in the code and covered by mocked automated tests, but has not been checked on the live app with the real model. Everything changed after 6 Dec 2026 is in this group.

## Live re-check, 7 Dec 2026
Checked by hand on the deployed polished version: (a) "can my 12 year old raft" gives a No, (b) booking 2 adults with ages and weights, (c) the booking card shows after the hold, (d) Squad Story opens under two messages without a crash, (e) owner login, confirm and release. Rows 14 and 15 of the test table are still pending a live recheck.
