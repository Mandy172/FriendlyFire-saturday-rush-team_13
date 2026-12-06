# Status sheet

Team 13 · Friendly Fire · Pawna Lake Adventures (concept)

Last updated: 6 December 2026 (code at commit `2f81986`)

The operator, slots, prices and limits are made-up concept data. This sheet copies the status table in the [README](../README.md). Live test results are in [`../tests.md`](../tests.md); test questions are in [`test-questions.md`](test-questions.md).

✓ = works, ◐ = partly, ✕ = not done

| Feature | Status | Note |
|---|---|---|
| Chat bot answers customer questions | ✓ | Answers from the operator data. Medical and weather answers depend on the AI following instructions and are less tested. |
| Check available slots | ✓ | Reads slot data and offers alternatives when a slot is full. |
| Check rules (age, weight, capacity) | ✓ | Enforced in code. A reply guard rewrites an unsafe "yes", even if the AI skips the rules tool. Known gaps are listed under Known limits in the README. |
| Save an enquiry | ✓ | Holds places in one locked database transaction. A changed group size updates the same enquiry. |
| Owner screen: list of enquiries | ✓ | Status filters, slots board, returning customers. Phone numbers are masked. |
| Owner screen: what was promised | ◐ | "Bot said" shows the exact reply the customer saw, for new enquiries. Older rows show a dash. |
| Owner screen: what needs a human | ✓ | "Needs owner" status, request types (refund, cancel, medical), follow-up assignment, confirm, release, mark done. |
| Tone dial and humour gate | ◐ | In the code and covered by mocked tests. Not live-tested. |
| Memes and jokes | ◐ | In the code and covered by mocked tests. Not live-tested. |
| Squad Story | ◐ | In the code and covered by mocked tests. Not live-tested on real phones; Web Share and Instagram untested on devices. |
| Voice chat | ◐ | Live-tested in headless Chrome with recorded speech (see `tests.md`). Not tested with a real person on a real mic. |
| Live deployment | ◐ | Live on Streamlit Community Cloud. Not on WhatsApp, and no OTP login in the demo. |

"Not live-tested" means the feature is in the code and covered by mocked automated tests, but has not been checked on the live app with the real model.
