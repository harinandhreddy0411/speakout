<p align="center"><img src="static/logo.svg" width="84" alt="SpeakOut logo" /></p>
<h1 align="center">SpeakOut!</h1>
<p align="center"><b>Ask about your cards, bills and EMIs out loud, in English, Hindi or Telugu.</b><br/>Built for people who find small text and busy screens hard.</p>

<p align="center">
  <a href="https://speakout-voice-companion.onrender.com"><b>Open the live demo</b></a>
  <!-- When the video is public, remove these comment marks and put in the real link:
  &nbsp;·&nbsp; <a href="https://youtu.be/YOUR_VIDEO_ID"><b>Watch the 3-minute video</b></a>
  -->
</p>
<p align="center"><sub>The demo runs on free hosting that sleeps when nobody visits, so the first load can take about 50 seconds. Please wait for the page to appear.<br/><b>This is a public demo: use sample or redacted data only.</b></sub></p>

<p align="center"><img src="docs/screenshots/home-desktop.png" width="760" alt="SpeakOut: a spoken question about a TV EMI and its answer, with the large microphone button" /></p>
<table align="center">
  <tr>
    <td align="center"><img src="docs/screenshots/home-phone.png" width="250" alt="SpeakOut on a phone" /><br/><sub>On a phone</sub></td>
    <td align="center"><img src="docs/screenshots/add-emi.png" width="440" alt="Adding an EMI with months paid and months left" /><br/><sub>Add an EMI: amount, months paid, months left</sub></td>
  </tr>
</table>

SpeakOut keeps your credit cards, bills and EMIs in one clean list and lets you **ask about them by voice in English, Hinglish, Hindi or Telugu**: what is due this week, how many EMI months are left, what is overdue. It reads the answer back and hands a payment to your UPI app only after you confirm.

It is a hackathon **prototype**. This README says exactly what is real and what is a demo.

## Use it
1. **Add your own data** (**+ Add** in the list below the microphone):
   - **Card or bill**: name, last 4 digits, total due, minimum due (cards), due date.
   - **EMI**: what it is for, paid through (one of your cards or a loan), monthly amount, total months, months already paid, next due date. It shows "8 months left" as you type.
   - Edit or delete anything with the pencil and bin icons. Editing a bill starts a new cycle, so it becomes unpaid again.
2. **Ask by voice** (Chrome or Edge, tap the big blue microphone) or type: *"What bills are due this week?"*, *"How many months left on my TV EMI?"*, *"What is overdue?"*. If two EMIs match, it asks which one; it never guesses.
3. **Pay**: *"Pay my BESCOM bill"* → it reads back biller, amount and date → say exactly **"Confirm pay"** (or tap **Confirm Payment**). Any negation cancels: *"I do not confirm payment"*, *"payment cheyyodhu"*, *"payment mat karo"*.
4. **Statements**: upload an encrypted bank statement PDF to read its bills and EMIs, and print a 22-point large-print copy. **On the public demo, use the sample statement or a redacted one.**
5. **Reset to sample data** (footer) restores the sample ledger.

## Run it
```bash
docker compose up --build        # no keys, no .env needed → http://localhost:8000
```
Without Docker: `pip install -r requirements.txt && uvicorn app.main:app --port 8000`.
Optional settings are in `.env.example`; the app starts and shows its main screen with none of them.
Tests: `pip install -r requirements-dev.txt && pytest`. End-to-end against a running server: `python scripts/smoke_http.py http://localhost:8000`.

## What is real, and what is a demo
| Part | Status |
|---|---|
| Your cards, bills and EMIs (add, edit, delete) | Real. Stored in your private session, with exact paise. |
| Voice questions, disambiguation, calendar windows ("next week", "on Friday", "overdue"), confirm-before-pay flow, language switching | Real, rule-based (no AI model, no keys) |
| Payments | **Demo.** The link pays only **Rs 1.00 to a placeholder UPI id**, never the bill amount, unless the host sets `SPEAKOUT_DEMO_VPA` to their own test id. A real credit-card payment goes through Bharat Connect (BBPS), which is not built. |
| "Mark Demo Payment Completed" | A demo button. A web page cannot know a UPI payment succeeded. |
| Sample data (HDFC, BESCOM, SBI, two card EMIs, a loan) | **Sample.** Replace it with your own with **Reset** and **+ Add**. |
| PDF Vault | Real unlock and parse, **verified on synthetic statements built for the tests, not on every bank's real PDF**. |
| Large-print PDF | Real. Every character of body and table text is 22 pt or larger (tested). English only. |

## Statement PDF support
* Unlocks encrypted PDFs with the password the person types (it also tries the upper- and lower-case form of that one password).
* Reads labelled lines (`Total Amount Due: Rs.14,820.60`, `Payment Due Date: 02/12/2026`) or a label row with the values underneath. Dates may be `2026-12-02`, `02/12/2026` or `02-Dec-2026`.
* Transactions need a date, a description and an amount. EMI rows are recognised, with tenure when the row says something like `EMI (8 of 12)` or `EMI 08/12`; credits (`Cr`) are never treated as EMIs.
* A layout it cannot read gets a message naming what is missing. It never falls back to sample data. Scanned (image-only) PDFs are refused. Limits: 10 MB, 30 pages.

## Privacy and data handling
- **The public demo is for sample or redacted data only.** Treat any hosted demo as untrusted with real financial documents, including this one.
- Each browser gets a random, HttpOnly cookie and its **own private ledger** (its own SQLite file). Visitors cannot see, change or download each other's data.
- A PDF file is read in memory and **never written to disk**; the password is never stored or logged.
- Everything you add or read from a statement stays in your private session and is **deleted after 30 minutes of inactivity**, when you press **Reset to sample data**, or when the server restarts. The number of live sessions is capped.
- Voice recognition uses your browser's speech service (in Chrome this sends audio to Google). Spoken replies use Microsoft's edge-tts service when reachable. Neither is operated by SpeakOut. Use the text box to avoid both.
- The server runs **one worker** on purpose: sessions live in that process's memory.

## Languages
All spoken replies exist in English, Hindi and Telugu (`app/i18n.py`), and the voice is chosen from the script of the text. The Hindi and Telugu text should be read by a native speaker before wider use. Some devices have no Telugu voice; then replies are shown as text and the app says so.

## Dependencies, and what happens if they fail
| Dependency | If it is slow, costly or gone |
|---|---|
| Browser speech recognition (Web Speech API) | Mic fails with a clear message; typing and the quick buttons keep working. Optional Sarvam speech-to-text can replace it (`SARVAM_API_KEY`). |
| edge-tts (unofficial Microsoft endpoint) | After 3 failures SpeakOut stops calling it for a minute and uses a browser voice, or shows text only. A paid TTS API could replace it behind `app/tts_service.py`. |
| Free hosting (Render) | The first request after idle can take ~50 s. Everything else is local to the server. |
| Everything else (rules, PDF, ledger) | Runs inside the container with no external service. |

## Known limits
* Rule-based understanding: unusual phrasings fall through to "I did not catch that" and the tap cards appear.
* Hindi "kal" can mean yesterday or tomorrow; it is read as tomorrow.
* Two cards from the same bank: voice can address only the first by bank name; use the full name or the buttons for the other.
* One spoken language per turn. No OCR. No real bank connection. Adding data by voice is not built; use the forms.

## Project structure
```
app/main.py            routes, per-visitor sessions, size and rate limits, add/edit/delete API
app/sessions.py        private ledger + conversation per browser, expiry, caps
app/state_machine.py   voice flow: query, pay, confirm (3-minute expiry), family hand-off, calendar windows
app/intent_engine.py   rule-based intent parsing, exact-confirmation check, disambiguation
app/i18n.py            every spoken sentence in en / hi / te
app/money.py           amounts as integer paise
app/numberwords.py     spoken Indian numbers (English, Hinglish, Hindi, Telugu)
app/pdf_service.py     in-memory PDF unlock, multi-layout parsing, 22 pt large-print export
app/db.py              one visitor's SQLite ledger
static/                the single-page UI (logo, styles, script)
tests/                 logic, HTTP, my-data and regression tests
scripts/smoke_http.py  end-to-end checks against a running server
```
