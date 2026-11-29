# Changes in this version

## Voice logic
- Only an exact "Confirm pay" opens a payment handoff. "I do not confirm payment", "never confirm pay" and "should I confirm pay now?" do not (a negation cancels a waiting payment).
- Disambiguation names win over counting words: "the LG one", "second one", "no, the fridge", "last one" and "రెండు" pick the right EMI. "The other one" and "the bigger one" make it ask again instead of guessing.
- Calendar windows are real: this week (7 days), next week, this weekend, a weekday, a month, next month. "Last week" gets an honest "I can only check bills that are due now or coming up".
- Overdue bills are announced ("overdue by 8 days") instead of silently dropping out of "due this week".
- "How much do I have to pay for HDFC?" is a question, not a payment order. Dates are spoken as "2 December", never as `2026-12-02`.
- Spoken Indian numbers are exact ("pachees hazaar" = 25,000, "dedh lakh" = 1,50,000) and the parser refuses to guess.

## Scam Shield
- New independent rule engine with real link analysis (look-alike and `@`-trick links, raw-IP and look-alike-letter hosts, shorteners, official-domain comparison), strong/weak evidence, negation handling, and extra recall (document requests, instant-loan, stock-tips, urgent-money, parcel-fee and task-job pitches) in English, Hinglish, Hindi and Telugu.
- Verdicts stay "red flags found" or "could not verify"; the app never says "safe". Real bank reminders with the bank's own link are not marked as scams.

## PDF
- Reads labelled statements with `DD/MM/YYYY`, `02-Dec-2026` or ISO dates, and statements that print a label row with values underneath. Credits are kept, EMI tenure patterns such as `EMI 08/12` are understood, amounts keep their paise.
- Accepts the typed password in its other letter case. An unrecognised layout names what is missing; it never falls back to sample data.

## Payment safety
- Without `SPEAKOUT_DEMO_VPA` the UPI link carries Rs 1.00 to a placeholder id and the screen says so. With your own test id it carries the real amount.
- A simulated sandbox bill can no longer overwrite a bill that came from an uploaded statement (clear 409 message).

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
