# Concept notes: what is real and what is imagined

Team 13 · The Next Bet x Bucketlistt: The Saturday Rush
Based on the code at commit `4e525ec`, our interview notes and our progress deck, 5 December 2026.

## The idea in short

A small operator misses enquiries while busy with customers. An assistant answers from the operator's data, remembers each customer, and puts every enquiry on one owner screen. The owner makes the sensitive decisions.

## Real

**Built in this repository**

- Customer web chat using Google Gemini (Streamlit app)
- Slot checks, with places held until the owner acts
- Age, weight and capacity checks written in code
- Updating an enquiry when the group size or time changes
- Saved memory for returning customers
- Cancellation, refund, medical, weather and other requests passed to the owner
- Owner screen: slots board, enquiries, assignment, follow-up notes, confirm and release
- Local SQLite database

"Built" means the code exists. For test status, see `tests.md`.

**Researched**

- Two interviews: Praful Manjrekar (homestay and water sports, Malvan) and a restaurant owner
- Both miss or struggle with messages when busy
- Praful mentions about 15–18 calls getting picked up
- The restaurant owner puts the cost of a hire at about ₹12,000–15,000, and says what he would pay for AI depends on accuracy

The interview notes come from AI-generated transcripts of Hindi and Marathi speech that are badly garbled in places. Nothing in them is a verbatim quote. Check key points against the audio.

## Imagined (concept)

| Item | Detail |
|---|---|
| Operator | "Pawna Lake Adventures (concept)" |
| Activities | River rafting, lake kayaking, zipline, lakeside camping |
| Slots and bookings | 12 and 13 December 2026, all made up |
| Prices, age and weight limits, safety notes | Marked `assumption`. **Not safety guidance** |
| Policies | Refund, reschedule, weather, group and payment rules |
| Deck examples | "Demo Beach Sports", parasailing, scuba, Rohan, Asha |
| Price | ₹1,499 per operator per month, proposed |
| Market size | 30 operators, giving ₹5,39,640 a year |
| First 20 customers | A plan, not signed customers |

## Not built

- WhatsApp or phone connection. The owner "replies on WhatsApp" outside the app
- Voice or Hinglish voice support
- Connection to OkGhumo
- Payments
- OTP login
- Cancelling a slot and rescheduling everyone
- Support for more than one operator
- Learning new answers after owner approval
- Automatic enforcement of the 24-hour reschedule rule

## Claims to fix or verify before presenting

| Deck says | What we can support |
|---|---|
| About 50 Saturday messages, reaches 3–4 | About 30 messages mentioned (unclear). "3–4" was not found |
| About 10–13 answered | Not in the interview notes. Only "15–18 calls picked up" is |
| Quote from Praful: "I will get a lot of messages…" | No verbatim quote can be taken from the transcripts. Verify with audio, or remove the quotation |
| "We asked Praful ₹2–3k" | Our interviewer suggested that range. No clear yes. His own figure may be about ₹1,000 (unclear) |
| Customer "asks on WhatsApp" | Planned. The demo is a web chat |
| Age and weight are "owner only" | The app answers published limits itself. The owner decides exceptions |

The restaurant owner also mentioned an average of ₹5,000 for a monthly subscription (unclear).

## Known risks

- A wrong safety answer. Code checks age and weight, but medical and weather handling relies on the AI following instructions
- The reply guard catches only certain wordings
- Anyone who knows a customer's number can log in as them
- The sample limits have not been confirmed by any operator
- The slot dates expire after 13 December 2026

## Next steps

1. Run the 15 tests in the live app and record results
2. Check the interview audio and correct the deck
3. Ask both owners directly whether they would pay ₹1,499 a month
4. Replace made-up values only with details an operator has confirmed
