# Changes in this version

## Your own data (replaces the simulated "demo billers")
- **+ Add** opens real forms: a card or bill (name, last 4 digits, total, minimum, due date) and an EMI (item, card or lender, monthly amount, total months, months already paid, next due date, with a live "N months left").
- Edit and delete for cards, bills, EMIs and statements. Saving an edited bill starts a new cycle. Deleting a card removes its EMIs. A waiting payment for an edited or deleted item is cancelled.
- Strict checks on both the page and the server (4 digits, positive amounts with at most 2 decimals, minimum not above total, months paid below total months, a real date).
- The scam-SMS checker and the simulated biller catalogue were removed: the app now does one job, bills and EMIs.

## Voice-first interface (PayPal-style look)
- The microphone is now the hero: a large blue **Tap to Speak** button in the middle of the first screen, large readable replies, Repeat and Family beside it, and the quick prompts under it. The bills, EMIs and totals sit below, quieter and smaller.
- New look: white cards on light grey, PayPal-style blue, pill buttons, gold for the payment action. New blue logo.

## Earlier interface changes
- Rebuilt layout: summary on top, a clean list of cards, bills and EMIs with status chips (Due in 2 days, Overdue by 3 days, Paid), progress bars for EMIs, and the voice assistant as a side panel (full width on phones with a large Tap to Speak button).
- Dates are shown as "2 Dec 2026". New logo, navy and saffron colour system, empty states, one form and dialog style.


## Logo and colours
- New logo: a speech bubble holding a voice waveform, with a matching wordmark whose "!" is a saffron waveform bar. Used in the header, the start screen and the browser tab icon (`static/logo.svg`, `static/favicon.svg`).
- New colour system (navy for trust, saffron for the voice action, warm paper background) replacing the purple/grey look across every screen, with design tokens in `:root`.
- Redesigned start screen, header, voice assistant panel (chat bubbles, status chip, prompt chips), a large saffron **Tap to Speak** button (full width on phones) and the summary card.

## Voice logic
- "payment cheyyodhu", "payment vaddu", "పేమెంట్ వద్దు", "payment mat karo" and "rehne do" now cancel a waiting payment and never start a new one.
- Only an exact "Confirm pay" opens a payment handoff. "I do not confirm payment", "never confirm pay" and "should I confirm pay now?" do not (a negation cancels a waiting payment).
- Disambiguation names win over counting words: "the LG one", "second one", "no, the fridge", "last one" and "రెండు" pick the right EMI. "The other one" and "the bigger one" make it ask again instead of guessing.
- Calendar windows are real: this week (7 days), next week, this weekend, a weekday, a month, next month. "Last week" gets an honest "I can only check bills that are due now or coming up".
- Overdue bills are announced ("overdue by 8 days") instead of silently dropping out of "due this week".
- "How much do I have to pay for HDFC?" is a question, not a payment order. Dates are spoken as "2 December", never as `2026-12-02`.
- Spoken Indian numbers are exact ("pachees hazaar" = 25,000, "dedh lakh" = 1,50,000) and the parser refuses to guess.

## PDF
- Reads labelled statements with `DD/MM/YYYY`, `02-Dec-2026` or ISO dates, and statements that print a label row with values underneath. Credits are kept, EMI tenure patterns such as `EMI 08/12` are understood, amounts keep their paise.
- Accepts the typed password in its other letter case. An unrecognised layout names what is missing; it never falls back to sample data.

## Payment safety
- Without `SPEAKOUT_DEMO_VPA` the UPI link carries Rs 1.00 to a placeholder id and the screen says so. With your own test id it carries the real amount.

## Privacy and isolation
- Every browser has its own private ledger and conversation (cookie + one SQLite file each). Sessions expire after 30 minutes of inactivity, are capped, are wiped on restart and can be reset with **Reset demo**.

## Correctness
- Loan EMIs have the same "changed while confirming" protection as bills; mark-paid is idempotent; an impossible due date is refused at upload.
- Money is stored as integer paise end to end (screen, speech, UPI link).
- Bank and month words match whole words ("duplicate" is not "LIC").

## Server and browser
- edge-tts circuit breaker, 0.9x speaking speed, voice chosen from the script of the text; size, page and rate limits; non-root container with a health check; exact dependency versions.
- Browser code: voice choice never picks a wrong-language voice, a failed audio decode falls back to a browser voice, the mic cannot stay disabled, network errors show readable messages, cookie warning, a 16px minimum for interface text.

## Tests
- 19 → 167 test cases (logic, HTTP, regression) plus `scripts/smoke_http.py`.
