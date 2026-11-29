# SpeakOut! — a voice-first bill companion for people who struggle with screens

**Live demo:** <https://speakout-voice-companion.onrender.com> (free hosting: the first load after idle can take about 50 seconds)

SpeakOut lets someone ask about credit-card bills, EMIs and utility dues by **voice, in English, Hinglish, Hindi or Telugu**, hear the answer read back, hand a payment to a UPI app only after an explicit confirmation, check a suspicious SMS, and print a **22-point large-print** copy of a statement.

It is a hackathon **prototype**. This README says exactly what is real and what is a demo.

## Try it in two minutes
1. Tap **Start**, then the mic (Chrome or Edge), or type into the box. Ask: *"What bills are due this week?"*
2. Ask *"How many months left on my HDFC EMI?"* Two EMIs match, so it asks which one. Answer *"the LG one"*, *"second one"* or *"the other one"* (the last one it will not guess: it asks again).
3. *"Pay my BESCOM bill"* → SpeakOut waits. Say *"I do not confirm payment"* → cancelled. Ask again, then say exactly **"Confirm pay"** or tap **Confirm Payment** → a demo UPI QR appears. Tap **Mark Demo Payment Completed** to see the totals update.
4. Switch language (top right, or say *"Hindi mein bolo"*) and ask again: the whole reply is spoken in that language.
5. **Scam SMS**: paste `Your SBI account will be blocked today. Update PAN: https://sbi-kyc-verify.in/update`. It is flagged because the link imitates a bank site. Now paste a real-looking reminder with the bank's own link: it is never called "safe".
6. **PDF Vault** → *Test with Sample Locked HDFC PDF* (`HARI4821`) → download the large-print PDF. You can also upload your own statement (see the layouts below).
7. **Reset demo** (footer) puts everything back to the sample data.

## Run it
```bash
docker compose up --build        # no keys, no .env needed → http://localhost:8000
```
Without Docker: `pip install -r requirements.txt && uvicorn app.main:app --port 8000`.
Optional settings are listed in `.env.example`; the app starts and shows its main screen with none of them.

Tests: `pip install -r requirements-dev.txt && pytest`.
Against a running server (real HTTP, cookies, privacy between browsers): `python scripts/smoke_http.py http://localhost:8000`.

## What is real, and what is a demo
| Part | Status |
|---|---|
| Voice questions, disambiguation, calendar windows ("next week", "on Friday", "overdue"), confirm-before-pay flow, language switching | Real, rule-based (no AI model, no keys) |
| Payments | **Demo.** The link pays only **Rs 1.00 to a placeholder UPI id**, never the bill amount, unless the host sets `SPEAKOUT_DEMO_VPA` to their own test id. A credit-card issuer is paid through Bharat Connect (BBPS), not a person-to-person link. |
| "Mark Demo Payment Completed" | A demo button. A web page cannot know a UPI payment succeeded. |
| "Demo billers" (ICICI, Axis, Kotak, Tata, Airtel, Jio) | **Demo.** Fixed sample amounts. Not live Bharat Connect (BBPS) data. |
| Money | Stored as integer paise: Rs 14,820.60 stays Rs 14,820.60 on screen, aloud and in the UPI link. |
| PDF Vault | Real unlock and parse, **verified on synthetic statements built for the tests, not on every bank's real PDF** (see below). |
| Large-print PDF | Real. Every character of body and table text is 22 pt or larger (tested). English only. |
| Scam Shield | Real rule engine. Says "red flags found" or "could not verify". **Never says a message is safe.** |

## Statement PDF support
* Unlocks encrypted PDFs with the password the person types (it also tries the upper- and lower-case form of that one password).
* Reads two layouts: labelled lines (`Total Amount Due: Rs.14,820.60`, `Payment Due Date: 02/12/2026`) or a label row with the values underneath. Dates may be `2026-12-02`, `02/12/2026` or `02-Dec-2026`.
* Transactions need a date, a description and an amount. EMI rows are recognised, with tenure when the row says something like `EMI (8 of 12)` or `EMI 08/12`; credits (`Cr`) are kept but never treated as EMIs.
* A layout it cannot read gets a message naming what is missing ("could not find the total amount due…"). It never falls back to sample data. Scanned (image-only) PDFs are refused: there is no OCR. Limits: 10 MB, 30 pages.
* Per-bank readers are the production plan.

## Privacy and data handling
- Each browser gets a random, HttpOnly cookie and its **own private ledger** (its own SQLite file). Visitors cannot see, change or download each other's data.
- A PDF file is read in memory and **never written to disk**; the password is never stored or logged.
- The figures read from a statement stay in your private session and are **deleted after 30 minutes of inactivity**, when you press **Reset demo**, or when the server restarts. The number of live sessions is capped.
- Voice recognition uses your browser's speech service (in Chrome this sends audio to Google). Spoken replies use Microsoft's edge-tts service when reachable. Neither is operated by SpeakOut. If you do not want that, use the text box.
- The server runs **one worker** on purpose: sessions live in that process's memory.

## Languages
All spoken replies exist in English, Hindi and Telugu (`app/i18n.py`), and the voice is chosen from the script of the text, so an English sentence is never sent to a Telugu voice. Only bill names, bank names and the command words *Confirm pay / Cancel / Pay it* stay as they are. The Hindi and Telugu text should be read by a native speaker before wider use. Browsers on some devices have no Telugu voice; then replies are shown as text and the app says so.

## Scam Shield
Evidence is **strong** (asks for an OTP, PIN or documents; a link that imitates a bank; an upfront fee; a remote-access app or APK; an official threatening arrest) or **weak** (urgency, a utility cut-off threat, "call this number", a KYC excuse, a prize, an instant-loan or stock-tips pitch, an urgent money request). Any strong sign, or two different weak ones, gives **red flags found**; anything else is **could not verify**.
* Every link is parsed and compared with the official domains of the bank named, so `hdfcbank.com.verify-now.top` and `https://hdfcbank.com@evil.xyz` are flagged while `alerts.hdfcbank.com` earns no alarm.
* "Never share your OTP" style warnings are not mistaken for requests (English, Hinglish, Hindi, Telugu).
* Hindi and Telugu coverage is a short list of high-value phrases; other wording in those scripts is reported honestly as not fully readable. The sender ID is optional because a web page cannot read it.
* It is a helper, not a guarantee: always check with the sender through a number you already trust.

## Dependencies, and what happens if they fail
| Dependency | If it is slow, costly or gone |
|---|---|
| Browser speech recognition (Web Speech API) | Mic fails with a clear message; typing and the quick buttons keep working. Optional Sarvam speech-to-text can replace it (`SARVAM_API_KEY`). |
| edge-tts (unofficial Microsoft endpoint) | After 3 failures SpeakOut stops calling it for a minute and uses a browser voice, or shows text only. A paid TTS API could replace it behind `app/tts_service.py`. |
| Free hosting (Render) | The first request after idle can take ~50 s. Everything else is local to the server. |
| Everything else (rules, PDF, ledger) | Runs inside the container with no external service. |

## About Wispr Flow
The text box accepts typed or dictated input, so a system-wide dictation tool such as Wispr Flow can fill it. SpeakOut contains no Wispr Flow integration code.

## Known limits
* Rule-based understanding: unusual phrasings fall through to "I did not catch that" and the tap cards appear.
* Hindi "kal" can mean yesterday or tomorrow; it is read as tomorrow.
* One spoken language per turn. No OCR. No real bank connection.

## Project structure
```
app/main.py            routes, per-visitor sessions, size and rate limits
app/sessions.py        private ledger + conversation per browser, expiry, caps
app/state_machine.py   voice flow: query, pay, confirm (3-minute expiry), family hand-off, calendar windows
app/intent_engine.py   rule-based intent parsing, exact-confirmation check, disambiguation
app/i18n.py            every spoken sentence in en / hi / te
app/money.py           amounts as integer paise
app/numberwords.py     spoken Indian numbers (English, Hinglish, Hindi, Telugu)
app/scam_detector.py   scam rule engine with link analysis
app/pdf_service.py     in-memory PDF unlock, multi-layout parsing, 22 pt large-print export
app/db.py              one visitor's SQLite ledger
static/                the single-page UI
tests/                 logic, HTTP and regression tests
scripts/smoke_http.py  end-to-end checks against a running server
```
