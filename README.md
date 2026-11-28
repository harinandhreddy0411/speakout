# SpeakOut! — Voice Financial Companion

**Voice-first bill and EMI answers, a careful two-step payment handoff, a scam-SMS checker, and 22pt large-print statements, built for older and low-vision users in India.**

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Render%20HTTPS-46E3B7?style=flat-square&logo=render)](https://speakout-voice-companion.onrender.com)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.165-009688?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Tests](https://img.shields.io/badge/pytest-101%20passing-brightgreen?style=flat-square&logo=pytest)](./tests)
[![Zero-Key Docker](https://img.shields.io/badge/Docker-Zero--Key%20Ready-2496ED?style=flat-square&logo=docker&logoColor=white)](./Dockerfile)

---

## Live Demo (HTTPS)

* **Live App:** [https://speakout-voice-companion.onrender.com](https://speakout-voice-companion.onrender.com)
* **Health Check:** [https://speakout-voice-companion.onrender.com/health](https://speakout-voice-companion.onrender.com/health)

> **Note for Judges:** Hosted on Render's free Docker tier. If the instance is asleep after 15 minutes of inactivity, the first page load takes about 45–50 seconds. Each visitor gets a **private** sample ledger, so nothing you do is visible to anyone else.

### 60-Second Judge Walkthrough
1. **Voice and language switching:** tap **Start with Voice**, allow the microphone, and ask *"What bills are due this week?"*, or say **"Switch to Telugu"** / **"Hindi mein bolo"**.
2. **Telugu / Hinglish EMI answers:** ask *"Naa TV EMI enni months pending undi?"* or *"నా టివి ఈఎంఐ కట్టు"*. The answer comes back in Telugu. Two matching EMIs? The app asks which one ("the LG one", "second", "రెండు") and never guesses.
3. **Two-step payment:** say **"Pay BESCOM"**, then exactly **"Confirm pay"** (or tap the big button). "Do not confirm pay" cancels. The handoff link is a **demo** (Rs 1.00 to a placeholder id unless the host sets `SPEAKOUT_DEMO_VPA`).
4. **Scam SMS Shield:** paste a message. Try a look-alike link such as `Your SBI account will be blocked today. Update PAN: https://sbi-kyc-verify.in/update`. The verdict explains *why*, and the best answer it ever gives is "no red flags found, not a guarantee".
5. **Link a bill (simulated Bharat Connect sandbox):** pick a card, loan or utility, enter a 10-digit mobile and last 4 digits, then ask about it by voice.
6. **PDF Vault:** load the sample locked HDFC PDF (`HARI4821`) or upload your own, then download the 22pt large-print PDF. **Delete my data now** wipes your private session.

---

## Run it

```bash
docker compose up --build
```

Open <http://localhost:8000> in **Chrome or Edge** (microphone access needs `localhost` or HTTPS).
No secret keys are needed: if a key is missing, that feature says so and the app keeps working.

Run the tests: `docker compose exec speakout pytest -q`

## What is real and what is a demo (read this first)

| Piece | Status |
|---|---|
| Ledger, EMI answers, disambiguation, payment confirmation state machine | Real logic over a SQLite ledger. No LLM does any money maths. |
| Starting data (HDFC, BESCOM, SBI, two card EMIs, loans) | **Sample data**, created relative to today, labelled as sample on screen. |
| "Link a bill" (Bharat Connect / BBPS) | **Simulated sandbox** with fixed demo bills. Production would use a licensed BBPS operating unit. |
| UPI handoff | **Demo.** Without `SPEAKOUT_DEMO_VPA` the link pays Rs 1.00 to a placeholder id, never the bill amount. With your own test UPI id set, it carries the real amount. Paying a credit-card issuer properly needs BBPS, not a person-to-person link. |
| "Mark demo payment completed" | A demo button. A web page cannot know a UPI payment succeeded. |
| Statement PDF | Real password unlock and parse (see layouts below). |

## Statement PDF support, honestly

* Unlocks encrypted PDFs with the password the user types (also tries its upper/lower-case form).
* Reads two layouts: labelled lines (`Total Amount Due: Rs.14,820`, `Payment Due Date: 02/12/2026`)
  or a label row with values underneath. Dates may be `YYYY-MM-DD`, `DD/MM/YYYY` or `02-Dec-2026`.
* Transactions need a date, a description and an amount. EMI rows are recognised, with tenure when the
  row says something like `EMI (8 of 12)` or `EMI 08/12`.
* **Verified against synthetic statements built for the test-suite, not against every bank's real
  PDF.** A bank whose layout differs gets a clear "could not find: …" message, never sample data.
  Per-bank readers are the production plan.
* Scanned (image-only) PDFs are rejected: there is no OCR.
* The large-print PDF uses 22pt or larger for every character (tested). It is English-only.

## Scam SMS checker

Rule-based and explainable. Evidence is **strong** (asks for an OTP/PIN, link that imitates a bank,
advance fee, remote-access app, APK install, official-threat script, text aimed at fooling an AI) or
**weak** (urgency, utility cut-off threat, call-this-number, KYC excuse, prize). Any strong signal,
or two different weak ones, is "high risk"; one weak is "verify first".

* It parses every link and compares the host with the official domains of the bank named, so
  `hdfcbank.com.verify-now.top` is flagged, `alerts.hdfcbank.com` is not.
* It **never says "safe"**. Best case: "no red flags found, not a guarantee", because it cannot see who
  sent the message or where a link really leads.
* Hindi and Telugu coverage is a short list of high-value phrases. The sender header is optional because
  a web page cannot read it.
* Design lineage: the strong/weak evidence idea and the never-say-safe rule come from my separate earlier
  project, Scamwall. No code was copied; this detector was written in Python for this build.

## Privacy

Each browser gets a random cookie and its **own** ledger database, so one visitor's statement can never
appear for another. Data is deleted after 2 hours without activity (`SPEAKOUT_SESSION_TTL_MIN`) or
immediately with "Delete my data now". The PDF file and its password are processed in memory and never
written to disk or logged. The numbers read from a statement are stored in that private ledger until deleted.

## Languages and voice

* English, Hindi, Telugu: replies for the core flow are written in the user's language and spoken by the
  voice that matches the script of the text.
* Hindi and Telugu strings have **not been proofread by a native speaker**.
* Speech recognition is the browser's Web Speech API (in Chrome this uses Google's servers, so it needs
  internet; Firefox is not supported). Speech output uses `edge-tts` with a 6 second timeout and falls back
  to the browser's voices. An optional `SARVAM_API_KEY` enables Sarvam speech-to-text.

## Dependencies and what happens if they fail

| Dependency | If it fails or becomes costly |
|---|---|
| Browser Web Speech (speech-to-text) | Type the question; tap-cards for the top bills appear after two failed attempts. |
| edge-tts (unofficial Microsoft voice endpoint) | Automatic fallback to browser speech synthesis. |
| Sarvam STT (optional) | Not used unless a key is set. |
| BBPS | Simulated sandbox only in this build. |

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `SPEAKOUT_DATA_DIR` | `/data` (Docker), `/tmp/speakout-data` | Where per-visitor databases live |
| `SPEAKOUT_SESSION_TTL_MIN` | `120` | Minutes of inactivity before a visitor's data is deleted |
| `SPEAKOUT_DEMO_VPA` | empty | Your own test UPI id; enables the real amount in the handoff |
| `SARVAM_API_KEY` | empty | Optional speech-to-text |
| `PORT` | `8000` | Server port |

## Known limitations

* Cannot interrupt a spoken answer by voice (the microphone is disabled while the app speaks).
* Keyword and pattern rules only; unusual phrasings fall through to "I did not catch that" and the tap cards.
* Hindi "kal" can mean yesterday or tomorrow; it is read as tomorrow.
* No OCR, no real bank connection, single language per spoken turn.

## Layout

`app/` backend (state machine, intent engine, i18n, number words, scam detector, PDF service, per-visitor
registry) · `static/` mobile web UI · `tests/` regression tests, one per reproduced bug.

---

## Architecture

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                        Browser Client (Vanilla JS / CSS)                    │
│  • Web Speech API (en-IN / hi-IN / te-IN, 5 alternatives + live mic meter)  │
│  • TTS playback (edge-tts -> browser speechSynthesis fallback)              │
│  • High-contrast responsive UI (voice workspace + synced private ledger)    │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │ HTTPS / REST  (random cookie = private session)
┌───────────────────────────────────▼─────────────────────────────────────────┐
│                         FastAPI Backend (app/main.py)                       │
│  ┌──────────────────────┐  ┌──────────────────────┐  ┌───────────────────┐  │
│  │ IntentEngine,        │  │ VoiceStateMachine    │  │ Scam detector     │  │
│  │ normalizer, numbers  │─▶│ • strict confirm     │  │ • link analysis   │  │
│  │ • STT phonetic repair│  │ • 3-min TTL          │  │ • strong/weak     │  │
│  │ • EN / HI / TE       │  │ • idempotency tokens │  │   evidence        │  │
│  └──────────────────────┘  └──────────┬───────────┘  └───────────────────┘  │
│                                       │                                     │
│  ┌──────────────────────┐  ┌──────────▼───────────┐  ┌───────────────────┐  │
│  │ PDF service          │  │ Per-visitor SQLite   │  │ TTS / optional    │  │
│  │ • in-memory unlock   │─▶│ ledger (app/owners)  │  │ Sarvam STT        │  │
│  │ • 22pt+ large print  │  │ • idle purge, delete │  │ • zero-key mode   │  │
│  └──────────────────────┘  └──────────────────────┘  └───────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Production roadmap (not built in this prototype)

1. **Live bill fetch and pay:** onboard through a licensed Bharat Connect (BBPS) operating unit. A BBPS bill fetch gives amount and due date, not remaining EMI tenure.
2. **EMI tenure:** an RBI-licensed Account Aggregator, or on-device notification parsing with no server upload. Verify what each data source actually provides before promising it.
