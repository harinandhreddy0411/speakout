# What could not be tested automatically, and how to check it (about 25 minutes)

The logic, HTTP and smoke tests pass. They do not cover a real browser, a microphone, Docker on your machine or the live link.
Please do these once before submitting.

## 1. Tests and the Docker check (5 min)
- [ ] `pip install -r requirements-dev.txt && pytest -q` → everything passes.
- [ ] `docker compose up --build` from a clean clone with **no `.env`** → open http://localhost:8000, the main screen shows.
- [ ] `python scripts/smoke_http.py http://localhost:8000` → ALL CHECKS PASSED.
- [ ] Push to GitHub and confirm the Actions run is green (both jobs).

## 2. Privacy between browsers (3 min)
- [ ] Open the app in a normal window and a private window. In window A mark BESCOM paid and load the sample PDF.
- [ ] Window B still shows BESCOM unpaid. **Reset demo** in A brings A back to sample data.

## 3. Voice, in Chrome on desktop and on a phone (10 min)
- [ ] English: "What bills are due this week?" → spoken answer. "Pay my BESCOM bill" → waits. "I do not confirm payment" → cancelled. Ask again, then "Confirm pay" → QR appears.
- [ ] "How many months left on my HDFC EMI?" → asks which one. "The LG one" → the LG fridge EMI.
- [ ] Hindi and Telugu: switch language, ask the same questions. The whole spoken reply is in that language.
- [ ] Telugu voice: does your device have one? If not, the app should say so once instead of staying silent.
- [ ] Mic denied, and offline: a readable message appears, typing still works.

## 4. Text-to-speech on the deployed link (3 min)
- [ ] On your Render URL, a spoken reply works. If edge-tts is blocked from Render's servers, replies must still arrive quickly (browser voice or text). `/health` → `dependencies`.
- [ ] Open the link after it has been idle (cold start ~50 s) before judging, or use an uptime pinger.

## 5. Adding your own data (3 min)
- [ ] **+ Add** → Card or bill: save a card with paise (for example 8940.50). It appears at the top of the list; the summary total changes. Ask by voice about it.
- [ ] **+ Add** → EMI: a loan EMI and a card EMI. "N months left" shows while typing. Edit one (pencil), delete one (bin, then confirm).
- [ ] Try an invalid entry (3 digits for the last 4, a minimum above the total): a clear message appears.

## 6. PDF (3 min)
- [ ] Sample locked PDF with the wrong password → clear error. Correct password → statement loads; the download opens and the text is large.
- [ ] **A real statement of yours**, redacted if you like → either it loads, or the message names what is missing. Tell me which, so a dedicated reader can be added.

## 7. Review the translations (you)
- [ ] Read the Telugu and Hindi strings in `app/i18n.py` and `static/app.js` (`UI_TEXT`). They were written carefully but not by a native speaker.

## 8. Before you submit
- [ ] Repo is public, `docker-compose.yml` publishes a port, `.env.example` is present, the app starts without `.env`.
- [ ] Optional: set `SPEAKOUT_DEMO_VPA` to your own test UPI id only on a machine you control.
- [ ] Tag the version you submit: `git tag submitted`.
