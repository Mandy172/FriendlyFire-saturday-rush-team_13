# Concept notes: what is real and what is imagined

Team 13 · The Next Bet x Bucketlistt: The Saturday Rush
Written for the hackathon on 5 December 2026. Updated on 7 December 2026 after the polish pass.

## The idea in short

A small operator misses enquiries while busy with customers. An assistant answers from the operator's data, remembers each customer, and puts every enquiry on one owner screen. The owner makes the sensitive decisions.

## Real

**Built in this repository**

- Customer web chat using Google Gemini (Streamlit app)
- Slot checks, with places held until the owner acts
- Age, weight and capacity checks written in code, so the model cannot override them
- Updating an enquiry when the group size or time changes
- Saved memory for returning customers
- Cancellation, refund, medical, weather and other requests passed to the owner
- Owner screen: slots board, enquiries with "Bot said", assignment, follow-up notes, confirm and release
- Fun layer: tone dial, jokes and memes, a squad quiz, light Hinglish replies, Squad Story with a shareable Squad Card
- Browser voice screen (the browser records, Gemini transcribes, gTTS speaks)
- Local SQLite database

"Built" means the code exists. For test status, see `docs/test-questions.md` and `docs/status.md`.

**Researched**

- Two informal interviews with small operators on the Maharashtra coast: a homestay and water sports operator, and a restaurant owner
- Both miss or struggle with messages when busy
- The homestay and water sports operator mentions about 15 to 18 calls getting picked up
- The restaurant owner puts the cost of a hire at about ₹12,000 to ₹15,000, and says what he would pay for AI depends on accuracy

The interview notes come from AI-generated transcripts of Hindi and Marathi speech that are badly garbled in places, so nothing here is a verbatim quote. Two people is a very small sample. It points to a real problem, but it is not proof of demand.

## Imagined (concept)

| Item | Detail |
|---|---|
| Operator | "Pawna Lake Adventures (concept)" |
| Activities | River rafting, lake kayaking, zipline, lakeside camping |
| Slots and bookings | One made-up weekend of slots (Saturday and Sunday). The dates roll forward to the next upcoming weekend when the data is read |
| Prices, age and weight limits, safety notes | Marked `assumption`. **Not safety guidance** |
| Policies | Refund, reschedule, weather, group and payment rules |
| Price | ₹1,499 per operator per month, proposed |
| Market size | 30 operators, giving ₹5,39,640 a year |
| First 20 customers | A plan, not signed customers |

## Not built

- WhatsApp or phone connection. The owner "replies on WhatsApp" outside the app
- Phone calls (the voice screen works only in the browser)
- Connection to OkGhumo
- Payments
- OTP login
- Cancelling a slot and rescheduling everyone
- Support for more than one operator
- Learning new answers after owner approval
- Automatic enforcement of the 24-hour reschedule rule

## Known risks

- A wrong safety answer. Code checks age and weight, but medical and weather handling relies on the AI following instructions
- The reply guard catches only certain wordings
- Anyone who knows a customer's number can log in as them
- The sample limits have not been confirmed by any operator

See `docs/KNOWN_LIMITS.md` for the full list.

## If this were taken further

1. Ask operators directly whether they would pay ₹1,499 a month, and measure how many enquiries turn into bookings
2. Replace made-up values only with details an operator has confirmed
3. Move from SQLite to a database that survives restarts
4. Support more than one operator
5. Re-check rows 14 and 15 of the live test table (`docs/test-questions.md`)