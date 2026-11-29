# Demo video guide (3 minutes or less, YouTube public or unlisted)

Aim for **2:40** so there is room for a slip. Everything below is something the app really does.
Practise the whole run twice before recording. Use Chrome, a quiet room, and speak a little slower than normal.

## Before you record (10 minutes)
1. Start the app the way a judge will: `docker compose up --build`, open http://localhost:8000.
2. Press **Reset demo** so the data is fresh, and close other tabs.
3. Make the browser zoom 110-125% so the text is readable in the video. Window size 1280x720 or larger.
4. Allow the microphone for the page. Do one test question and check you hear the spoken reply.
5. Have these ready to paste (in a Notepad window): the scam text, and the bank reminder text (below).
6. Recording tool: **OBS Studio** (free) with *Desktop audio* and *Microphone* both on, or Windows **Win+G** (Game Bar) if you do not want to install anything. Check the sound of the first 10 seconds before you do the whole take.

## Shot list and what to say
| Time | On screen | What you say / do |
|---|---|---|
| 0:00-0:12 | The main screen | "Many older adults in India cannot read their credit-card app. The text is tiny and dark, there is no zoom, so they wait for a relative, pay late fees, or fall for fake bill SMS. SpeakOut lets them just ask." |
| 0:12-0:40 | Tap **Start**, mic | Say "What bills are due this week?" Let the spoken answer play. Point at the amounts and the spoken date (not a number string). |
| 0:40-1:05 | Switch language | Say "Switch to Telugu", then "Naa TV EMI enni months pending undi?" It finds two EMIs and asks which. Say "the LG one". Show the Telugu answer: 4 months left. "It never guesses: two EMIs, so it asks." |
| 1:05-1:45 | Payment | Say "Pay my BESCOM bill". It reads back biller, amount and date. Say "I do not confirm payment" and show it cancel: "a sentence that merely contains the words never pays." Ask again, say exactly **"Confirm pay"**. The QR appears. Point at the notice: "This is a demo link that pays Rs 1 to a test ID. Production goes through Bharat Connect." |
| 1:45-2:10 | Scam Shield | Paste `Your SBI account will be blocked today. Update PAN: https://sbi-kyc-verify.in/update`. Show **red flags** and the reason "link imitates a bank". Then paste `HDFC Bank: Your card XX4821 statement is generated. Total Due Rs 14,820.00. Pay at https://www.hdfcbank.com/pay`. Show **could not verify**: "It never says safe." |
| 2:10-2:30 | PDF Vault | Tap *Test with Sample Locked HDFC PDF* (password `HARI4821`). Download the large-print PDF and open it: "Every character is 22 point or larger." |
| 2:30-2:50 | Repo / terminal or the deck's last slide | "One Docker command, no keys. If speech or voice services fail, it falls back to typing and browser voices. Code and live link in the description." |

## Text to paste
- Scam: `Your SBI account will be blocked today. Update PAN: https://sbi-kyc-verify.in/update`
- Real-looking reminder: `HDFC Bank: Your card XX4821 statement is generated. Total Due Rs 14,820.00. Pay at https://www.hdfcbank.com/pay`

## Do not say (these are not true of this build)
- "Zero retention" or "no data stored" (say: private session, deleted after 30 minutes or on Reset demo).
- "Real payments", "live Bharat Connect", "works with every bank's PDF".
- "Detects all scams" or "safe" (it never says safe).

## If something goes wrong while recording
- No Telugu voice on your PC: the app shows the Telugu text and says no voice is installed. Say so on camera, or record the Telugu part on an Android phone and cut it in.
- Mic not heard: use the text box; the app treats typed and spoken input the same way.
- Cut the take rather than talking through a long delay. A clean 2:30 beats a messy 3:00.

## After recording
1. Trim the start and end. Check the length is **under 3:00**.
2. Upload to YouTube, set it to **Unlisted** (or Public), title "SpeakOut! - voice-first bill companion (India Runs on Voice, Round 2)".
3. Description: the GitHub link, the live link, and the line `docker compose up --build`.
4. Open the YouTube link in a private window while logged out to be sure it plays, and keep it public or unlisted until at least **Dec 2**.
