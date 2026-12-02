const SESSION_ID = `session-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
const SPEECH_LANG_MAP = { en: "en-IN", hi: "hi-IN", te: "te-IN" };
const LANGUAGE_SHORT_LABELS = { en: "English", hi: "हिंदी", te: "తెలుగు" };
const LANGUAGE_SUBTITLES = {
  en: 'Indian English • Say "Switch to Hindi" or "Telugu" anytime',
  hi: 'हिंदी / Hinglish • भाषा बदलने के लिए "Switch to English" बोलें',
  te: 'తెలుగు / Tenglish • భాష మార్చడానికి "Switch to English" అనండి',
};
const SILENCE_SUBMIT_DELAY_MS = 2200;
const STOP_FLUSH_FALLBACK_MS = 1400;

let activeLang = "en";
let lastLedger = { bills: [], card_emis: [], loan_emis: [], statements: [], summary: {} };
let knownItemKeys = null;
let justAddedKey = null;
let sarvamSttEnabled = false;

let audioContext = null;
let recognition = null;
let mediaRecorder = null;
let recordedChunks = [];
let micStream = null;
let micMeterFrame = null;

let isListening = false;
let isSpeaking = false;
let activeConfirmToken = null;
let activeConfirmExpiresAt = null;
let activeConfirmInitialDuration = 180;
let activeHandoffEntity = null;
let activeAudioElement = null;
let confirmTimerHandle = null;

let silenceTimeoutHandle = null;
let stopFallbackHandle = null;
let accumulatedFinalTranscript = "";
let latestInterimTranscript = "";
let latestAlternatives = [];
let hasSubmittedCurrentSession = false;
let userStoppedManually = false;

const ttsAudioCache = new Map();
let cachedBrowserVoices = [];

const statusSnapshot = {
  stt: "Checking...",
  tts: "edge-tts (locked female voice)",
  sarvam: "Checking...",
  timezone: "Asia/Kolkata",
  ledgerMode: "Checking...",
};

const ui = {
  launchSplashOverlay: document.getElementById("launchSplashOverlay"),
  startExperienceButton: document.getElementById("startExperienceButton"),
  languageTriggerButton: document.getElementById("languageTriggerButton"),
  languageTriggerLabel: document.getElementById("languageTriggerLabel"),
  httpContextWarning: document.getElementById("httpContextWarning"),
  activeVoiceModeLabel: document.getElementById("activeVoiceModeLabel"),
  fsmStateBadge: document.getElementById("fsmStateBadge"),
  conversationThread: document.getElementById("conversationThread"),
  liveSpeechPreview: document.getElementById("liveSpeechPreview"),
  liveSpeechText: document.getElementById("liveSpeechText"),
  micLevelFill: document.getElementById("micLevelFill"),
  paymentConfirmSheet: document.getElementById("paymentConfirmSheet"),
  confirmCountdownLabel: document.getElementById("confirmCountdownLabel"),
  confirmCountdownFill: document.getElementById("confirmCountdownFill"),
  confirmSheetSummary: document.getElementById("confirmSheetSummary"),
  confirmPaymentButton: document.getElementById("confirmPaymentButton"),
  cancelPaymentButton: document.getElementById("cancelPaymentButton"),
  confirmAskFamilyButton: document.getElementById("confirmAskFamilyButton"),
  handoffReceiptCard: document.getElementById("handoffReceiptCard"),
  handoffBadge: document.getElementById("handoffBadge"),
  closeHandoffCardButton: document.getElementById("closeHandoffCardButton"),
  handoffCardTitle: document.getElementById("handoffCardTitle"),
  handoffCardSummary: document.getElementById("handoffCardSummary"),
  upiQrSection: document.getElementById("upiQrSection"),
  upiQrContainer: document.getElementById("upiQrContainer"),
  upiPayeeVpaText: document.getElementById("upiPayeeVpaText"),
  copyUpiVpaButton: document.getElementById("copyUpiVpaButton"),
  whatsappMessagePreview: document.getElementById("whatsappMessagePreview"),
  handoffCardNotice: document.getElementById("handoffCardNotice"),
  upiIntentButton: document.getElementById("upiIntentButton"),
  markDemoPaidButton: document.getElementById("markDemoPaidButton"),
  whatsappHandoffButton: document.getElementById("whatsappHandoffButton"),
  largePrintReceiptCard: document.getElementById("largePrintReceiptCard"),
  closeLargePrintButton: document.getElementById("closeLargePrintButton"),
  downloadLargePrintButton: document.getElementById("downloadLargePrintButton"),
  repeatVoiceButton: document.getElementById("repeatVoiceButton"),
  primaryMicButton: document.getElementById("primaryMicButton"),
  micButtonLabel: document.getElementById("micButtonLabel"),
  askFamilyDockButton: document.getElementById("askFamilyDockButton"),
  commandInputForm: document.getElementById("commandInputForm"),
  commandTextInput: document.getElementById("commandTextInput"),
  heroTotalDueAmount: document.getElementById("heroTotalDueAmount"),
  heroBreakdownText: document.getElementById("heroBreakdownText"),
  heroBillsCount: document.getElementById("heroBillsCount"),
  heroEmisCount: document.getElementById("heroEmisCount"),
  heroNextDueDate: document.getElementById("heroNextDueDate"),
  quickActionPdfVault: document.getElementById("quickActionPdfVault"),
  billsCountBadge: document.getElementById("billsCountBadge"),
  emisCountBadge: document.getElementById("emisCountBadge"),
  statementsCountBadge: document.getElementById("statementsCountBadge"),
  billsTabPanel: document.getElementById("billsTabPanel"),
  emisTabPanel: document.getElementById("emisTabPanel"),
  statementsTabPanel: document.getElementById("statementsTabPanel"),
  activeBillsContainer: document.getElementById("activeBillsContainer"),
  activeEmisContainer: document.getElementById("activeEmisContainer"),
  savedStatementsContainer: document.getElementById("savedStatementsContainer"),
  openDiagnosticsButton: document.getElementById("openDiagnosticsButton"),
  diagnosticsModalBackdrop: document.getElementById("diagnosticsModalBackdrop"),
  diagnosticsListBody: document.getElementById("diagnosticsListBody"),
  languageModalBackdrop: document.getElementById("languageModalBackdrop"),
  pdfModalBackdrop: document.getElementById("pdfModalBackdrop"),
  pdfUploadInput: document.getElementById("pdfUploadInput"),
  pdfDropzoneLabel: document.getElementById("pdfDropzoneLabel"),
  pdfPasswordField: document.getElementById("pdfPasswordField"),
  togglePasswordVisibility: document.getElementById("togglePasswordVisibility"),
  unlockPdfButton: document.getElementById("unlockPdfButton"),
  loadSampleLockedButton: document.getElementById("loadSampleLockedButton"),
  pdfStatusFeedback: document.getElementById("pdfStatusFeedback"),
  resetDemoButton: document.getElementById("resetDemoButton"),
  cookieWarning: document.getElementById("cookieWarning"),
};

function formatINR(value) {
  const n = Number(value || 0);
  const hasPaise = Math.abs(n - Math.round(n)) > 0.004;
  return `₹${n.toLocaleString("en-IN", {
    minimumFractionDigits: hasPaise ? 2 : 0,
    maximumFractionDigits: hasPaise ? 2 : 0,
  })}`;
}

// Short messages the browser itself speaks or shows. Longer replies come from the server, already translated.
const UI_TEXT = {
  greeting: {
    en: "SpeakOut is ready. Ask about your bills or EMIs, or tap any card.",
    hi: "स्पीकआउट तैयार है। अपने बिल या ईएमआई के बारे में पूछिए, या किसी कार्ड को टैप कीजिए।",
    te: "స్పీక్‌అవుట్ సిద్ధంగా ఉంది. మీ బిల్లులు లేదా ఈఎంఐ గురించి అడగండి, లేదా ఏదైనా కార్డ్‌ను ట్యాప్ చేయండి.",
  },
  whatsapp_opened: {
    en: "Opened WhatsApp with your bill summary. Tap Family anytime if you want to share again.",
    hi: "आपके बिल का सारांश व्हाट्सऐप में खुल गया है। दोबारा भेजना हो तो कभी भी 'Family' दबाइए।",
    te: "మీ బిల్లు సారాంశంతో వాట్సాప్ తెరవబడింది. మళ్లీ పంపాలంటే ఎప్పుడైనా 'Family' నొక్కండి.",
  },
  server_unreachable: {
    en: "Could not reach the SpeakOut server. Check your internet connection and try again.",
    hi: "स्पीकआउट सर्वर से संपर्क नहीं हो सका। अपना इंटरनेट जाँचिए और दोबारा कोशिश कीजिए।",
    te: "స్పీక్‌అవుట్ సర్వర్‌ను చేరుకోలేకపోయాను. మీ ఇంటర్నెట్‌ను తనిఖీ చేసి మళ్లీ ప్రయత్నించండి.",
  },
  too_many: {
    en: "Too many requests. Please wait a moment and try again.",
    hi: "बहुत ज़्यादा अनुरोध हो गए हैं। कृपया थोड़ी देर रुककर दोबारा कोशिश कीजिए।",
    te: "చాలా ఎక్కువ అభ్యర్థనలు. దయచేసి కొద్దిసేపు ఆగి మళ్లీ ప్రయత్నించండి.",
  },
  server_error: {
    en: "Something went wrong on the server. Please try again.",
    hi: "सर्वर पर कुछ गड़बड़ हो गई। कृपया दोबारा कोशिश कीजिए।",
    te: "సర్వర్‌లో ఏదో తప్పు జరిగింది. దయచేసి మళ్లీ ప్రయత్నించండి.",
  },
  no_voice: {
    en: "This device has no English voice installed, so replies are shown as text only.",
    hi: "इस डिवाइस में हिंदी आवाज़ इंस्टॉल नहीं है, इसलिए जवाब केवल लिखे हुए दिखाए जाएँगे।",
    te: "ఈ పరికరంలో తెలుగు వాయిస్ ఇన్‌స్టాల్ చేయలేదు, అందుకే సమాధానాలు టెక్స్ట్‌గా మాత్రమే చూపబడతాయి.",
  },
  pick_file: {
    en: "Please choose a statement PDF file first.",
    hi: "कृपया पहले स्टेटमेंट पीडीएफ फ़ाइल चुनिए।",
    te: "దయచేసి ముందుగా స్టేట్‌మెంట్ పీడీఎఫ్ ఫైల్‌ను ఎంచుకోండి.",
  },
};

function uiText(key) {
  const entry = UI_TEXT[key] || {};
  return entry[activeLang] || entry.en || "";
}

function friendlyStatus(status) {
  if (status === 429) return uiText("too_many");
  if (status === 413) return "That file is too large.";
  if (status >= 500) return uiText("server_error");
  return uiText("server_error");
}

// Every network call goes through here: it never throws, and it always returns a readable message.
async function apiFetch(url, options = {}) {
  try {
    const res = await fetch(url, { credentials: "same-origin", ...options });
    let data = null;
    try {
      data = await res.json();
    } catch (_) {
      data = null;
    }
    if (!res.ok) {
      const raw = data && data.detail;
      const detail =
        typeof raw === "string"
          ? raw
          : Array.isArray(raw) && raw.length
          ? raw.map((d) => String((d && d.msg) || "").replace(/^Value error, /, "")).filter(Boolean).join(" ")
          : friendlyStatus(res.status);
      return { ok: false, status: res.status, data: data || {}, detail };
    }
    return { ok: true, status: res.status, data: data || {}, detail: "" };
  } catch (_) {
    return { ok: false, status: 0, data: {}, detail: uiText("server_unreachable") };
  }
}

function postJson(url, body) {
  return apiFetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

function loadBrowserVoices() {
  if ("speechSynthesis" in window) {
    cachedBrowserVoices = window.speechSynthesis.getVoices() || [];
  }
}

if ("speechSynthesis" in window) {
  loadBrowserVoices();
  window.speechSynthesis.onvoiceschanged = loadBrowserVoices;
}

function selectConsistentFemaleVoice(lang) {
  // Returns a voice in the SAME language only, or null. A voice in another language would read
  // Telugu or Hindi text as silence or noise, so there is deliberately no cross-language fallback.
  loadBrowserVoices();
  const targetLang = (SPEECH_LANG_MAP[lang] || "en-IN").toLowerCase();
  const shortLang = targetLang.split("-")[0];
  const maleNames = new Set(["ravi", "david", "mark", "hemant", "madhur", "mohan", "prabhat", "george", "daniel", "male"]);
  const femaleNames = new Set(["neerja", "swara", "shruti", "heera", "kalpana", "zira", "aria", "samantha", "female"]);
  const words = (voice) => voice.name.toLowerCase().split(/[^a-z]+/).filter(Boolean);

  const sameLanguage = cachedBrowserVoices.filter((v) => v.lang.toLowerCase().startsWith(shortLang));
  const notMale = sameLanguage.filter((v) => !words(v).some((w) => maleNames.has(w)));
  const isFemale = (v) => words(v).some((w) => femaleNames.has(w));

  return (
    notMale.find((v) => v.lang.toLowerCase() === targetLang && isFemale(v)) ||
    notMale.find(isFemale) ||
    notMale.find((v) => v.lang.toLowerCase() === targetLang) ||
    notMale[0] ||
    null
  );
}

function ensureAudioContext() {
  if (!audioContext) {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (AudioCtx) {
      audioContext = new AudioCtx();
    }
  }
  if (audioContext && audioContext.state === "suspended") {
    audioContext.resume();
  }
}

function playTone(freqStart, freqEnd, durationSec, waveType = "sine") {
  ensureAudioContext();
  if (!audioContext) return;
  const osc = audioContext.createOscillator();
  const gain = audioContext.createGain();
  osc.type = waveType;
  osc.frequency.setValueAtTime(freqStart, audioContext.currentTime);
  osc.frequency.linearRampToValueAtTime(freqEnd, audioContext.currentTime + durationSec);
  gain.gain.setValueAtTime(0.11, audioContext.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.001, audioContext.currentTime + durationSec);
  osc.connect(gain);
  gain.connect(audioContext.destination);
  osc.start();
  osc.stop(audioContext.currentTime + durationSec);
}

function playListeningEarcon() {
  playTone(440, 660, 0.14, "sine");
}

function playDoneEarcon() {
  playTone(520, 760, 0.15, "triangle");
}

function playErrorEarcon() {
  playTone(250, 170, 0.22, "sawtooth");
}

function stopMicMeter() {
  if (micMeterFrame) {
    cancelAnimationFrame(micMeterFrame);
    micMeterFrame = null;
  }
  if (micStream) {
    micStream.getTracks().forEach((t) => t.stop());
    micStream = null;
  }
  ui.micLevelFill.style.width = "12%";
}

async function startMicMeter(existingStream = null) {
  try {
    ensureAudioContext();
    if (!audioContext || !navigator.mediaDevices) return;
    const stream = existingStream || (await navigator.mediaDevices.getUserMedia({ audio: true }));
    if (!existingStream) {
      micStream = stream;
    }
    const source = audioContext.createMediaStreamSource(stream);
    const analyser = audioContext.createAnalyser();
    analyser.fftSize = 256;
    source.connect(analyser);
    const dataArray = new Uint8Array(analyser.frequencyBinCount);

    const tick = () => {
      if (!isListening) {
        stopMicMeter();
        return;
      }
      analyser.getByteFrequencyData(dataArray);
      let sum = 0;
      for (let i = 0; i < dataArray.length; i += 1) {
        sum += dataArray[i];
      }
      const avg = sum / dataArray.length;
      const pct = Math.min(100, Math.max(12, Math.round((avg / 64) * 100)));
      ui.micLevelFill.style.width = `${pct}%`;
      micMeterFrame = requestAnimationFrame(tick);
    };
    tick();
  } catch (_) {}
}

function setStateChip(label, mode = "idle") {
  ui.fsmStateBadge.textContent = label;
  ui.fsmStateBadge.classList.remove("listening", "speaking");
  if (mode === "listening" || mode === "speaking") {
    ui.fsmStateBadge.classList.add(mode);
  }
}

function appendChatMessage(role, text) {
  const bubble = document.createElement("div");
  bubble.className = `chat-bubble ${role}`;
  bubble.textContent = text;
  ui.conversationThread.appendChild(bubble);
  ui.conversationThread.scrollTop = ui.conversationThread.scrollHeight;
}

function applyLanguageSelectionUI(langCode) {
  activeLang = langCode;
  ui.languageTriggerLabel.textContent = LANGUAGE_SHORT_LABELS[langCode] || "English";
  ui.activeVoiceModeLabel.textContent = LANGUAGE_SUBTITLES[langCode] || LANGUAGE_SUBTITLES.en;
  document.querySelectorAll(".language-option-row").forEach((row) => {
    row.classList.toggle("active", row.dataset.lang === langCode);
  });
}

function renderDiagnosticsModal() {
  ui.diagnosticsListBody.innerHTML = "";
  const entries = [
    ["Speech Recognition (STT)", statusSnapshot.stt],
    ["Voice Playback (TTS)", statusSnapshot.tts],
    ["Ledger Mode", statusSnapshot.ledgerMode],
    ["Sarvam AI", statusSnapshot.sarvam],
    ["Server Timezone", statusSnapshot.timezone],
  ];
  entries.forEach(([label, val]) => {
    const row = document.createElement("div");
    row.className = "diagnostic-item";
    const strong = document.createElement("strong");
    strong.textContent = `${label}: `;
    row.appendChild(strong);
    row.appendChild(document.createTextNode(val));
    ui.diagnosticsListBody.appendChild(row);
  });
}

function stopConfirmCountdown() {
  if (confirmTimerHandle) {
    clearInterval(confirmTimerHandle);
    confirmTimerHandle = null;
  }
  activeConfirmExpiresAt = null;
}

function updateCountdownFromServerExpiry() {
  if (!activeConfirmExpiresAt) return;
  const remaining = Math.max(0, Math.round(activeConfirmExpiresAt - Date.now() / 1000));
  const mins = Math.floor(remaining / 60);
  const secs = String(remaining % 60).padStart(2, "0");
  ui.confirmCountdownLabel.textContent = `${mins}:${secs} left`;
  const pct = Math.min(100, Math.max(0, (remaining / activeConfirmInitialDuration) * 100));
  ui.confirmCountdownFill.style.width = `${pct}%`;

  if (remaining === 0) {
    stopConfirmCountdown();
    ui.paymentConfirmSheet.classList.add("hidden");
    activeConfirmToken = null;
  }
}

function startConfirmCountdown(expiresAtEpoch) {
  stopConfirmCountdown();
  const nowSec = Date.now() / 1000;
  activeConfirmExpiresAt = expiresAtEpoch || nowSec + 180;
  activeConfirmInitialDuration = Math.max(1, Math.round(activeConfirmExpiresAt - nowSec));
  updateCountdownFromServerExpiry();
  confirmTimerHandle = setInterval(updateCountdownFromServerExpiry, 1000);
}

function clearVoiceTimers() {
  if (silenceTimeoutHandle) {
    clearTimeout(silenceTimeoutHandle);
    silenceTimeoutHandle = null;
  }
  if (stopFallbackHandle) {
    clearTimeout(stopFallbackHandle);
    stopFallbackHandle = null;
  }
}

function getCombinedTranscript() {
  return `${accumulatedFinalTranscript} ${latestInterimTranscript}`.trim();
}

function resetMicButtonUI() {
  isListening = false;
  stopMicMeter();
  ui.primaryMicButton.classList.remove("listening");
  ui.micButtonLabel.textContent = "Tap to Speak";
  ui.liveSpeechPreview.classList.add("hidden");
  ui.liveSpeechText.textContent = "";
}

function abortRecognitionImmediately() {
  clearVoiceTimers();
  if (recognition && isListening) {
    try {
      recognition.abort();
    } catch (_) {}
  }
  if (mediaRecorder && mediaRecorder.state === "recording") {
    try {
      mediaRecorder.stop();
    } catch (_) {}
  }
  resetMicButtonUI();
}

function submitCollectedTranscript() {
  clearVoiceTimers();
  if (hasSubmittedCurrentSession) return;
  hasSubmittedCurrentSession = true;

  const finalSpeech = getCombinedTranscript();
  const alts = [...latestAlternatives];
  resetMicButtonUI();

  if (finalSpeech) {
    sendVoiceTurn(finalSpeech, alts);
  } else {
    playErrorEarcon();
    setStateChip("No Speech");
    appendChatMessage("assistant", "I did not hear any words. Check your microphone, tap Speak again, or type below.");
  }
}

function finishListeningGracefully() {
  clearVoiceTimers();
  userStoppedManually = true;
  ui.micButtonLabel.textContent = "Processing...";
  setStateChip("Processing...");

  if (mediaRecorder && mediaRecorder.state === "recording") {
    mediaRecorder.stop();
    return;
  }

  if (recognition && isListening) {
    try {
      recognition.stop();
    } catch (_) {
      submitCollectedTranscript();
      return;
    }
    stopFallbackHandle = setTimeout(() => {
      submitCollectedTranscript();
    }, STOP_FLUSH_FALLBACK_MS);
  } else {
    submitCollectedTranscript();
  }
}

// Resolves true only if the audio really played to the end, so a failed decode can fall back to a browser voice.
async function playBase64Audio(audioBase64) {
  return new Promise((resolve) => {
    const audio = new Audio(`data:audio/mp3;base64,${audioBase64}`);
    activeAudioElement = audio;
    audio.onended = () => resolve(true);
    audio.onerror = () => resolve(false);
    audio.play().catch(() => resolve(false));
  });
}

const noVoiceNoticeShown = new Set();

async function speakAloud(text, lang) {
  hasSubmittedCurrentSession = true;
  abortRecognitionImmediately();
  isSpeaking = true;
  ui.primaryMicButton.disabled = true;
  setStateChip("Speaking", "speaking");

  if (activeAudioElement) {
    activeAudioElement.pause();
    activeAudioElement = null;
  }
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }

  const cacheKey = `${lang}::${text}`;
  let playedServerAudio = false;

  if (ttsAudioCache.has(cacheKey)) {
    const cached = ttsAudioCache.get(cacheKey);
    statusSnapshot.tts = `edge-tts cached (${cached.voice})`;
    renderDiagnosticsModal();
    playedServerAudio = await playBase64Audio(cached.audio_base64);
  } else {
    const tts = await postJson("/api/tts", { text, lang });
    if (tts.ok) {
      const data = tts.data;
      if (data.provider === "edge-tts" && data.audio_base64) {
        ttsAudioCache.set(cacheKey, { audio_base64: data.audio_base64, voice: data.voice });
        statusSnapshot.tts = `edge-tts (${data.voice})`;
        renderDiagnosticsModal();
        playedServerAudio = await playBase64Audio(data.audio_base64);
        if (!playedServerAudio) ttsAudioCache.delete(cacheKey);
      } else {
        statusSnapshot.tts = `Browser voice fallback (${data.fallback_reason || "offline"})`;
        renderDiagnosticsModal();
      }
    } else {
      statusSnapshot.tts = `Browser voice fallback (${tts.detail})`;
      renderDiagnosticsModal();
    }
  }

  if (!playedServerAudio && "speechSynthesis" in window) {
    const chosenVoice = selectConsistentFemaleVoice(lang);
    if (!chosenVoice) {
      // No voice in this language on this device: say so once, in text, instead of staying silent without a reason.
      if (!noVoiceNoticeShown.has(lang)) {
        noVoiceNoticeShown.add(lang);
        appendChatMessage("assistant", uiText("no_voice"));
      }
    } else {
      await new Promise((resolve) => {
        const utter = new SpeechSynthesisUtterance(text);
        utter.voice = chosenVoice;
        utter.lang = chosenVoice.lang;
        utter.rate = 0.92;
        utter.pitch = 1.04;
        // Some browsers never fire onend: never leave the mic button disabled forever.
        const guard = setTimeout(resolve, Math.max(6000, text.length * 140));
        const done = () => {
          clearTimeout(guard);
          resolve();
        };
        utter.onend = done;
        utter.onerror = done;
        window.speechSynthesis.speak(utter);
      });
    }
  }

  isSpeaking = false;
  ui.primaryMicButton.disabled = false;
  setStateChip("Ready");
}

function mountQrSvgSafely(svgMarkup) {
  ui.upiQrContainer.innerHTML = "";
  if (!svgMarkup) {
    ui.upiQrSection.classList.add("hidden");
    return;
  }
  try {
    const parser = new DOMParser();
    const xmlDoc = parser.parseFromString(svgMarkup, "image/svg+xml");
    const svgEl = xmlDoc.documentElement;
    if (svgEl && svgEl.tagName.toLowerCase() === "svg") {
      svgEl.setAttribute("width", "176");
      svgEl.setAttribute("height", "176");
      ui.upiQrContainer.appendChild(document.importNode(svgEl, true));
      ui.upiQrSection.classList.remove("hidden");
      return;
    }
  } catch (_) {}
  ui.upiQrSection.classList.add("hidden");
}

async function dismissActiveHandoffCard(notifyServer = true) {
  ui.handoffReceiptCard.classList.add("hidden");
  ui.upiQrSection.classList.add("hidden");
  ui.whatsappMessagePreview.classList.add("hidden");
  activeHandoffEntity = null;
  if (notifyServer) {
    try {
      await fetch("/api/session/dismiss-handoff", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: SESSION_ID }),
      });
    } catch (_) {}
  }
}

// ======================================================================================
// Cards, bills, EMIs and statements: list, add, edit, delete
// ======================================================================================
const ICONS = {
  speaker: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/></svg>',
  edit: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>',
  trash: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14"/><path d="M10 11v6M14 11v6"/></svg>',
  download: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v12M7 11l5 5 5-5M4 20h16"/></svg>',
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function getBillerInitials(name) {
  return name.split(" ").filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
}

function parseIsoDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
  return m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) : null;
}

function formatDate(iso) {
  const d = parseIsoDate(iso);
  return d ? d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "";
}

function daysUntil(iso) {
  const d = parseIsoDate(iso);
  if (!d) return null;
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((d - today) / 86400000);
}

function dueStatus(iso, paid) {
  if (paid) return { text: "Paid", tone: "ok" };
  const n = daysUntil(iso);
  if (n === null) return { text: "", tone: "neutral" };
  if (n < 0) return { text: `Overdue by ${-n} day${n === -1 ? "" : "s"}`, tone: "late" };
  if (n === 0) return { text: "Due today", tone: "due" };
  if (n === 1) return { text: "Due tomorrow", tone: "due" };
  if (n <= 7) return { text: `Due in ${n} days`, tone: "due" };
  return { text: `Due ${formatDate(iso)}`, tone: "neutral" };
}

function iconButton(label, icon, onClick, extra = "") {
  const b = el("button", `icon-btn ${extra}`.trim());
  b.type = "button";
  b.title = label;
  b.setAttribute("aria-label", label);
  b.innerHTML = icon;
  b.addEventListener("click", onClick);
  return b;
}

function actionButton(label, className, onClick) {
  const b = el("button", className, label);
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
}

function buildRow({ key, avatarClass, initials, title, sub, amount, amountSub, status, extra, actions, paid }) {
  const row = el("div", `row${paid ? " is-paid" : ""}${justAddedKey === key ? " just-added" : ""}`);
  row.dataset.key = key;
  const main = el("div", "row-main");
  main.appendChild(el("span", `avatar ${avatarClass || ""}`.trim(), initials));
  const text = el("div", "row-text");
  text.appendChild(el("div", "row-title", title));
  text.appendChild(el("div", "row-sub", sub));
  if (extra) text.appendChild(extra);
  main.appendChild(text);
  row.appendChild(main);

  const money = el("div", "row-money");
  money.appendChild(el("div", "row-amount", amount));
  if (amountSub) money.appendChild(el("div", "row-amount-sub", amountSub));
  row.appendChild(money);

  const side = el("div", "row-side");
  if (status && status.text) side.appendChild(el("span", `status status-${status.tone}`, status.text));
  const act = el("div", "row-actions");
  actions.forEach((a) => act.appendChild(a));
  side.appendChild(act);
  row.appendChild(side);
  return row;
}

function emptyState(title, text, buttonLabel, onClick) {
  const box = el("div", "empty-state");
  box.appendChild(el("h3", "empty-title", title));
  box.appendChild(el("p", "empty-text", text));
  if (buttonLabel) box.appendChild(actionButton(buttonLabel, "btn btn-primary", onClick));
  return box;
}

function renderLedgerDashboard(ledger) {
  lastLedger = ledger;
  const bills = ledger.bills || [];
  const cardEmis = ledger.card_emis || [];
  const loanEmis = ledger.loan_emis || [];
  const statements = ledger.statements || [];
  const summary = ledger.summary || {};

  ui.heroTotalDueAmount.textContent = formatINR(summary.total_cycle_due || 0);
  ui.heroBreakdownText.textContent = summary.breakdown_text || "Add a card or bill to get started.";
  ui.heroBillsCount.textContent = String(summary.unpaid_bill_count ?? bills.length);
  ui.heroEmisCount.textContent = String(summary.emi_count ?? cardEmis.length + loanEmis.length);
  ui.heroNextDueDate.textContent = summary.next_due_date ? formatDate(summary.next_due_date) : "None";
  ui.billsCountBadge.textContent = String(summary.bill_count ?? bills.length);
  ui.emisCountBadge.textContent = String(summary.emi_count ?? cardEmis.length + loanEmis.length);
  ui.statementsCountBadge.textContent = String(summary.statement_count ?? statements.length);

  // ---- cards and bills
  ui.activeBillsContainer.innerHTML = "";
  if (!bills.length) {
    ui.activeBillsContainer.appendChild(
      emptyState("No cards or bills yet", "Add a credit card or a utility bill. SpeakOut will read out what is due and when.", "Add a card or bill", () => openAddModal("bill"))
    );
  }
  bills.forEach((bill) => {
    const paid = bill.status === "PAID";
    const emiCount = cardEmis.filter((e) => e.card_bill_id === bill.id).length;
    const isCard = bill.bill_type === "CREDIT_CARD";
    const sub = `${isCard ? "Credit card" : "Bill"} ••${bill.account_last4}${emiCount ? ` · ${emiCount} EMI${emiCount > 1 ? "s" : ""} included` : ""}`;
    const actions = [];
    if (!paid) actions.push(actionButton("Pay", "btn btn-primary btn-sm", () => sendVoiceTurn(`Pay my ${bill.biller_key} bill`)));
    actions.push(iconButton("Read aloud", ICONS.speaker, () => sendVoiceTurn(`What is my ${bill.biller_key} bill?`)));
    actions.push(iconButton("Edit", ICONS.edit, () => openAddModal("bill", { bill })));
    actions.push(iconButton("Delete", ICONS.trash, () => deleteBill(bill, emiCount), "danger"));
    ui.activeBillsContainer.appendChild(
      buildRow({
        key: `bill:${bill.id}`,
        avatarClass: isCard ? "" : "utility",
        initials: getBillerInitials(bill.biller_name),
        title: bill.biller_name,
        sub,
        amount: formatINR(bill.total_due),
        amountSub: paid ? "Paid this cycle" : isCard ? `Minimum ${formatINR(bill.min_due)}` : "Total due",
        status: dueStatus(bill.due_date, paid),
        actions,
        paid,
      })
    );
  });

  // ---- EMIs
  ui.activeEmisContainer.innerHTML = "";
  const emis = [
    ...cardEmis.map((e) => ({
      kind: "card", id: e.id, raw: e, key: `card_emi:${e.id}`, paid: e.card_status === "PAID",
      title: e.merchant_name, sub: `On ${e.biller_name} ••${e.account_last4}`, monthly: e.monthly_amount,
      done: e.paid_months, total: e.total_months, left: e.remaining_months, due: e.due_date,
      ask: `How many months left on my ${e.merchant_name} EMI?`, pay: `Pay ${e.merchant_name}`,
    })),
    ...loanEmis.map((l) => ({
      kind: "loan", id: l.id, raw: l, key: `loan_emi:${l.id}`, paid: l.status === "PAID",
      title: l.item_name, sub: `${l.lender_name} · loan`, monthly: l.monthly_amount,
      done: l.paid_months, total: l.total_months, left: l.remaining_months, due: l.due_date,
      ask: `How many months left on my ${l.item_name} EMI?`, pay: `Pay ${l.lender_name}`,
    })),
  ];
  if (!emis.length) {
    ui.activeEmisContainer.appendChild(
      emptyState("No EMIs yet", "Add an EMI with its monthly amount and how many months you have paid. SpeakOut will tell you how many are left.", "Add an EMI", () => openAddModal("emi"))
    );
  }
  emis.forEach((e) => {
    const known = e.total && e.left != null;
    const pct = known ? Math.min(100, Math.round((e.done / e.total) * 100)) : 0;
    const progress = el("div", "progress");
    const track = el("div", "progress-track");
    const fill = el("div", "progress-fill");
    fill.style.width = `${pct}%`;
    track.appendChild(fill);
    progress.appendChild(track);
    progress.appendChild(el("div", "progress-label", known ? `${e.done} of ${e.total} paid · ${e.left} month${e.left === 1 ? "" : "s"} left` : "Months left not listed"));
    const actions = [];
    if (!e.paid) actions.push(actionButton("Pay", "btn btn-primary btn-sm", () => sendVoiceTurn(e.pay)));
    actions.push(iconButton("Read aloud", ICONS.speaker, () => sendVoiceTurn(e.ask)));
    actions.push(iconButton("Edit", ICONS.edit, () => openAddModal("emi", { emi: e })));
    actions.push(iconButton("Delete", ICONS.trash, () => deleteEmi(e), "danger"));
    ui.activeEmisContainer.appendChild(
      buildRow({
        key: e.key, avatarClass: e.kind === "loan" ? "loan" : "", initials: getBillerInitials(e.title), title: e.title,
        sub: e.sub, amount: `${formatINR(e.monthly)}/month`, amountSub: `Next ${formatDate(e.due)}`,
        status: dueStatus(e.due, e.paid), extra: progress, actions, paid: e.paid,
      })
    );
  });

  // ---- statements
  ui.savedStatementsContainer.innerHTML = "";
  if (!statements.length) {
    ui.savedStatementsContainer.appendChild(emptyState("No statements yet", "Upload a bank statement PDF to read its bills and EMIs and print a large-print copy.", "", null));
  }
  statements.forEach((stmt) => {
    const dl = el("a", "btn btn-secondary btn-sm");
    dl.href = `/api/pdf/large-print/${stmt.id}`;
    dl.target = "_blank";
    dl.rel = "noopener";
    dl.textContent = "Large-print PDF";
    ui.savedStatementsContainer.appendChild(
      buildRow({
        key: `statement:${stmt.id}`, avatarClass: "statement", initials: getBillerInitials(stmt.biller_name),
        title: `${stmt.biller_name} · ${stmt.period_label}`,
        sub: `••${stmt.account_last4} · due ${formatDate(stmt.due_date)} · ${(stmt.transactions || []).length} transactions`,
        amount: formatINR(stmt.total_due), amountSub: stmt.is_sample ? "Sample statement" : "From your PDF", status: null,
        actions: [dl, iconButton("Delete", ICONS.trash, () => deleteStatement(stmt), "danger")], paid: false,
      })
    );
  });
  fillEmiViaOptions();
}

// Remember which rows exist so a newly added one can be highlighted.
function applyLedgerFromServer(ledger) {
  const keys = new Set([
    ...(ledger.bills || []).map((b) => `bill:${b.id}`),
    ...(ledger.card_emis || []).map((e) => `card_emi:${e.id}`),
    ...(ledger.loan_emis || []).map((l) => `loan_emi:${l.id}`),
  ]);
  justAddedKey = null;
  if (knownItemKeys) {
    for (const k of keys) if (!knownItemKeys.has(k)) { justAddedKey = k; break; }
  }
  knownItemKeys = keys;
  renderLedgerDashboard(ledger);
  if (justAddedKey) {
    if (justAddedKey.startsWith("bill:")) switchLedgerTab("bills");
    else switchLedgerTab("emis");
    const fresh = document.querySelector(".row.just-added");
    if (fresh) fresh.scrollIntoView({ block: "center", behavior: "smooth" });
  }
}

// ---------------------------------------------------------------------- confirm dialog
function askConfirm(title, text, okLabel = "Delete") {
  return new Promise((resolve) => {
    document.getElementById("confirmModalTitle").textContent = title;
    document.getElementById("confirmModalText").textContent = text;
    const ok = document.getElementById("confirmModalOk");
    const cancel = document.getElementById("confirmModalCancel");
    ok.textContent = okLabel;
    const finish = (value) => {
      closeModal("confirmModalBackdrop");
      ok.onclick = null;
      cancel.onclick = null;
      resolve(value);
    };
    ok.onclick = () => finish(true);
    cancel.onclick = () => finish(false);
    openModal("confirmModalBackdrop");
    cancel.focus();
  });
}

async function afterChange(result, doneMessage) {
  if (!result.ok) {
    appendChatMessage("assistant", result.detail);
    return;
  }
  applyLedgerFromServer(result.data.ledger);
  if (doneMessage) appendChatMessage("assistant", doneMessage);
}

async function deleteBill(bill, emiCount) {
  const extra = emiCount ? ` Its ${emiCount} EMI${emiCount > 1 ? "s" : ""} will be removed too.` : "";
  if (!(await askConfirm(`Delete ${bill.biller_name}?`, `This removes it from your list.${extra}`))) return;
  await afterChange(await apiFetch(`/api/bills/${bill.id}`, { method: "DELETE" }), `${bill.biller_name} was deleted.`);
}

async function deleteEmi(e) {
  if (!(await askConfirm(`Delete ${e.title}?`, "This EMI will be removed from your list."))) return;
  await afterChange(await apiFetch(`/api/emis/${e.kind}/${e.id}`, { method: "DELETE" }), `${e.title} was deleted.`);
}

async function deleteStatement(stmt) {
  if (!(await askConfirm(`Delete this statement?`, `${stmt.biller_name} (${stmt.period_label}) will be removed.`))) return;
  await afterChange(await apiFetch(`/api/statements/${stmt.id}`, { method: "DELETE" }));
}

// ---------------------------------------------------------------------- add / edit forms
const addState = { kind: "bill", billType: "CREDIT_CARD", editBillId: null, editEmi: null };
const $ = (id) => document.getElementById(id);

function showFormError(id, message) {
  const box = $(id);
  box.textContent = message || "";
  box.classList.toggle("hidden", !message);
}

function setBillType(type) {
  addState.billType = type;
  document.querySelectorAll("#billTypeSwitch .segment").forEach((b) => b.classList.toggle("active", b.dataset.billType === type));
  $("billMinField").classList.toggle("hidden", type !== "CREDIT_CARD");
  $("billLast4Label").textContent = type === "CREDIT_CARD" ? "Last 4 digits of card" : "Last 4 digits of account or consumer number";
  $("billName").placeholder = type === "CREDIT_CARD" ? "e.g. HDFC Millennia" : "e.g. BESCOM electricity, Airtel postpaid";
}

function setAddKind(kind) {
  addState.kind = kind;
  document.querySelectorAll("#addKindSwitch .segment").forEach((b) => b.classList.toggle("active", b.dataset.kind === kind));
  $("billForm").classList.toggle("hidden", kind !== "bill");
  $("emiForm").classList.toggle("hidden", kind !== "emi");
  showFormError("billFormError", "");
  showFormError("emiFormError", "");
}

function fillEmiViaOptions(selected) {
  const select = $("emiVia");
  const current = selected || select.value;
  select.innerHTML = "";
  (lastLedger.bills || [])
    .filter((b) => b.bill_type === "CREDIT_CARD")
    .forEach((b) => {
      const opt = document.createElement("option");
      opt.value = `card:${b.id}`;
      opt.textContent = `${b.biller_name} credit card ••${b.account_last4}`;
      select.appendChild(opt);
    });
  const loan = document.createElement("option");
  loan.value = "loan";
  loan.textContent = "A loan or finance company";
  select.appendChild(loan);
  if (current && [...select.options].some((o) => o.value === current)) select.value = current;
  $("emiLenderField").classList.toggle("hidden", select.value !== "loan");
}

function updateRemainingHint() {
  const total = parseInt($("emiTotalMonths").value, 10);
  const paid = parseInt($("emiPaidMonths").value || "0", 10);
  const hint = $("emiRemainingHint");
  hint.textContent = Number.isFinite(total) && Number.isFinite(paid) && paid >= 0 && paid < total ? `${total - paid} month${total - paid === 1 ? "" : "s"} left to pay` : "";
}

function openAddModal(kind = "bill", editing = null) {
  addState.editBillId = editing && editing.bill ? editing.bill.id : null;
  addState.editEmi = editing && editing.emi ? editing.emi : null;
  const isEdit = Boolean(editing);
  $("addKindSwitch").classList.toggle("hidden", isEdit);
  $("addModalTitle").textContent = isEdit ? (kind === "bill" ? "Edit card or bill" : "Edit EMI") : "Add to SpeakOut";
  $("addModalSubtitle").textContent = isEdit
    ? "Saving counts as a new cycle: it becomes unpaid again."
    : "Enter the figures from your bill or EMI schedule.";
  setAddKind(kind);

  const b = editing && editing.bill;
  setBillType(b ? b.bill_type : "CREDIT_CARD");
  $("billName").value = b ? b.biller_name : "";
  $("billLast4").value = b ? b.account_last4 : "";
  $("billDueDate").value = b ? b.due_date : "";
  $("billTotal").value = b ? b.total_due : "";
  $("billMin").value = b && b.bill_type === "CREDIT_CARD" ? b.min_due : "";

  const e = editing && editing.emi;
  fillEmiViaOptions(e ? (e.kind === "card" ? `card:${e.raw.card_bill_id}` : "loan") : undefined);
  if (e) $("emiVia").disabled = true; else $("emiVia").disabled = false;
  $("emiItem").value = e ? e.title : "";
  $("emiLender").value = e && e.kind === "loan" ? e.raw.lender_name : "";
  $("emiMonthly").value = e ? e.monthly : "";
  $("emiDueDate").value = e ? e.due : "";
  $("emiTotalMonths").value = e ? e.total : "";
  $("emiPaidMonths").value = e ? e.done : "";
  updateRemainingHint();
  openModal("addModalBackdrop");
  (kind === "bill" ? $("billName") : $("emiItem")).focus();
}

function positiveNumber(value) {
  const n = Number(value);
  return Number.isFinite(n) && n > 0 ? n : null;
}

$("openAddButton").addEventListener("click", () => openAddModal(
  !$("emisTabPanel").classList.contains("hidden") ? "emi" : "bill"
));
document.querySelectorAll("#addKindSwitch .segment").forEach((b) => b.addEventListener("click", () => setAddKind(b.dataset.kind)));
document.querySelectorAll("#billTypeSwitch .segment").forEach((b) => b.addEventListener("click", () => setBillType(b.dataset.billType)));
$("emiVia").addEventListener("change", () => $("emiLenderField").classList.toggle("hidden", $("emiVia").value !== "loan"));
["emiTotalMonths", "emiPaidMonths"].forEach((id) => $(id).addEventListener("input", updateRemainingHint));

$("billForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const name = $("billName").value.trim();
  const total = positiveNumber($("billTotal").value);
  const minRaw = $("billMin").value.trim();
  if (name.length < 2) return showFormError("billFormError", "Enter the name of the card or bill.");
  if (!/^\d{4}$/.test($("billLast4").value.trim())) return showFormError("billFormError", "Enter exactly 4 digits.");
  if (!$("billDueDate").value) return showFormError("billFormError", "Choose the due date.");
  if (!total) return showFormError("billFormError", "Enter the total amount due, more than 0.");
  if (addState.billType === "CREDIT_CARD" && minRaw && (positiveNumber(minRaw) === null || Number(minRaw) > total))
    return showFormError("billFormError", "The minimum due must be more than 0 and not more than the total.");
  showFormError("billFormError", "");
  const body = {
    name, bill_type: addState.billType, last4: $("billLast4").value.trim(), total_due: String(total),
    min_due: addState.billType === "CREDIT_CARD" && minRaw ? minRaw : null, due_date: $("billDueDate").value,
  };
  const button = $("billSaveButton");
  button.disabled = true;
  const result = addState.editBillId
    ? await apiFetch(`/api/bills/${addState.editBillId}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
    : await postJson("/api/bills", body);
  button.disabled = false;
  if (!result.ok) return showFormError("billFormError", result.detail);
  closeModal("addModalBackdrop");
  await afterChange(result, `${name} was saved. Ask me about it any time.`);
});

$("emiForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const item = $("emiItem").value.trim();
  const via = $("emiVia").value;
  const monthly = positiveNumber($("emiMonthly").value);
  const totalMonths = parseInt($("emiTotalMonths").value, 10);
  const paidMonths = parseInt($("emiPaidMonths").value || "0", 10);
  if (item.length < 2) return showFormError("emiFormError", "Enter what the EMI is for.");
  if (via === "loan" && $("emiLender").value.trim().length < 2) return showFormError("emiFormError", "Enter the lender's name.");
  if (!monthly) return showFormError("emiFormError", "Enter the monthly EMI amount, more than 0.");
  if (!Number.isInteger(totalMonths) || totalMonths < 1 || totalMonths > 120) return showFormError("emiFormError", "Total months must be between 1 and 120.");
  if (!Number.isInteger(paidMonths) || paidMonths < 0 || paidMonths >= totalMonths) return showFormError("emiFormError", "Months already paid must be less than the total months.");
  if (!$("emiDueDate").value) return showFormError("emiFormError", "Choose the next EMI due date.");
  showFormError("emiFormError", "");
  const isLoan = via === "loan";
  const body = {
    kind: isLoan ? "loan" : "card", card_bill_id: isLoan ? null : Number(via.split(":")[1]),
    lender: isLoan ? $("emiLender").value.trim() : null, item, monthly: String(monthly),
    total_months: totalMonths, paid_months: paidMonths, due_date: $("emiDueDate").value,
  };
  const button = $("emiSaveButton");
  button.disabled = true;
  const editing = addState.editEmi;
  const result = editing
    ? await apiFetch(`/api/emis/${editing.kind}/${editing.id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
    : await postJson("/api/emis", body);
  button.disabled = false;
  if (!result.ok) return showFormError("emiFormError", result.detail);
  closeModal("addModalBackdrop");
  await afterChange(result, `${item} was saved. It has ${totalMonths - paidMonths} months left.`);
});


async function loadHealthAndLedger() {
  const [healthRes, ledgerRes] = await Promise.all([apiFetch("/health"), apiFetch("/api/ledger")]);

  if (healthRes.ok) {
    const h = healthRes.data;
    sarvamSttEnabled = Boolean(h.sarvam_stt_enabled);
    const sttSupported = Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);
    statusSnapshot.stt = sarvamSttEnabled
      ? `Sarvam AI Saarika (${SPEECH_LANG_MAP[activeLang]})`
      : !window.isSecureContext
      ? "Mic disabled (non-HTTPS)"
      : sttSupported
      ? `Web Speech (${SPEECH_LANG_MAP[activeLang]}) + 5-Alt Domain Reranker`
      : "Browser STT unavailable";
    statusSnapshot.sarvam = (h.dependencies && h.dependencies.sarvam_api) || "Key not set";
    statusSnapshot.timezone = h.timezone;
  } else {
    statusSnapshot.stt = healthRes.detail;
  }

  if (ledgerRes.ok) {
    statusSnapshot.ledgerMode = ledgerRes.data.is_sample_data
      ? "Private session: sample data"
      : "Private session: contains an uploaded statement";
    applyLedgerFromServer(ledgerRes.data);
  } else {
    statusSnapshot.ledgerMode = ledgerRes.detail;
  }

  renderDiagnosticsModal();
}

async function sendVoiceTurn(transcriptText, alternatives = []) {
  const trimmed = transcriptText.trim();
  if (!trimmed) return;

  const isRepeatCommand = trimmed.toLowerCase() === "repeat";
  if (!isRepeatCommand) {
    appendChatMessage("user", trimmed);
  }
  setStateChip(isRepeatCommand ? "Replaying..." : "Checking...");

  const result = await postJson("/api/voice/turn", {
    session_id: SESSION_ID,
    text: trimmed,
    lang: activeLang,
    alternatives,
  });
  if (!result.ok) {
    playErrorEarcon();
    setStateChip("Error");
    appendChatMessage("assistant", result.detail);
    return;
  }
  applyTurnResponse(result.data);
}

function applyTurnResponse(data) {
  if (data.switched_lang) {
    applyLanguageSelectionUI(data.switched_lang);
    loadHealthAndLedger();
  }

  if (data.intent === "REPEAT") {
    setStateChip("Replaying", "speaking");
    speakAloud(data.spoken_text, data.lang || activeLang);
    return;
  }

  setStateChip((data.state || "Ready").replace(/_/g, " "));
  appendChatMessage("assistant", data.display_text || "");

  if (data.preserve_ui) {
    playDoneEarcon();
    speakAloud(data.spoken_text, data.lang || activeLang);
    return;
  }

  if (data.intent === "QUERY_EMI") {
    switchLedgerTab("emis");
  } else if (data.intent === "QUERY_BILLS_DUE") {
    switchLedgerTab("bills");
  } else if (data.intent === "PRINT_STATEMENT") {
    switchLedgerTab("statements");
  }

  if (data.requires_confirm_twin && data.confirm_token) {
    activeConfirmToken = data.confirm_token;
    ui.confirmSheetSummary.textContent = data.display_text;
    ui.paymentConfirmSheet.classList.remove("hidden");
    startConfirmCountdown(data.confirm_expires_at);
  } else {
    stopConfirmCountdown();
    ui.paymentConfirmSheet.classList.add("hidden");
    activeConfirmToken = null;
  }

  if (data.handoff) {
    activeHandoffEntity = {
      entity_type: data.handoff.entity_type,
      entity_id: data.handoff.entity_id,
    };
    ui.handoffReceiptCard.classList.remove("hidden");
    ui.handoffBadge.textContent = "UPI Payment Handoff";
    ui.handoffCardTitle.textContent = data.handoff.biller_name;
    ui.handoffCardSummary.textContent = `${formatINR(data.handoff.amount)} (${data.handoff.amount_type.replace(/_/g, " ")})`;
    ui.upiPayeeVpaText.textContent = data.handoff.payee_vpa || "speakout.demo@upi";
    ui.copyUpiVpaButton.textContent = "Copy ID";
    mountQrSvgSafely(data.handoff.upi_qr_svg);
    ui.whatsappMessagePreview.classList.add("hidden");
    ui.handoffCardNotice.textContent = `${data.handoff.mode_notice} ${data.handoff.ios_notice}`;
    ui.upiIntentButton.href = data.handoff.upi_uri;
    ui.upiIntentButton.classList.remove("hidden");
    ui.markDemoPaidButton.classList.remove("hidden");
    ui.whatsappHandoffButton.classList.add("hidden");
  } else if (data.whatsapp_url) {
    activeHandoffEntity = null;
    ui.handoffReceiptCard.classList.remove("hidden");
    ui.handoffBadge.textContent = "Family Approval";
    ui.handoffCardTitle.textContent = "Share Bill Details on WhatsApp";
    ui.handoffCardSummary.textContent = "Exact message ready to send:";
    ui.upiQrSection.classList.add("hidden");
    ui.whatsappMessagePreview.textContent = data.whatsapp_summary || "";
    ui.whatsappMessagePreview.classList.remove("hidden");
    ui.handoffCardNotice.textContent = "Closes automatically after sharing. Tap Family anytime to share again.";
    ui.upiIntentButton.classList.add("hidden");
    ui.markDemoPaidButton.classList.add("hidden");
    ui.whatsappHandoffButton.href = data.whatsapp_url;
    ui.whatsappHandoffButton.classList.remove("hidden");
  } else {
    dismissActiveHandoffCard(false);
  }

  if (data.statement_id) {
    ui.largePrintReceiptCard.classList.remove("hidden");
    ui.downloadLargePrintButton.href = `/api/pdf/large-print/${data.statement_id}`;
  } else {
    ui.largePrintReceiptCard.classList.add("hidden");
  }

  if (data.open_file_picker) {
    openModal("pdfModalBackdrop");
  }

  if (data.show_fallback_cards) {
    playErrorEarcon();
  } else {
    playDoneEarcon();
  }

  speakAloud(data.spoken_text, data.lang || activeLang);
}

async function startSarvamRecording() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    micStream = stream;
    recordedChunks = [];
    mediaRecorder = new MediaRecorder(stream);

    mediaRecorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) {
        recordedChunks.push(e.data);
      }
    };

    mediaRecorder.onstop = async () => {
      const blob = new Blob(recordedChunks, { type: "audio/webm" });
      resetMicButtonUI();
      setStateChip("Transcribing...");
      const formData = new FormData();
      formData.append("audio", blob, "voice.webm");
      formData.append("lang", activeLang);
      try {
        const res = await fetch("/api/stt", { method: "POST", body: formData });
        const data = await res.json();
        if (res.ok && data.transcript) {
          sendVoiceTurn(data.transcript, []);
        } else {
          playErrorEarcon();
          setStateChip("STT Error");
          appendChatMessage("assistant", data.detail || "Could not transcribe audio. Please try again.");
        }
      } catch (_) {
        playErrorEarcon();
        setStateChip("Error");
        appendChatMessage("assistant", "Transcription request failed. Please try again.");
      }
    };

    isListening = true;
    ui.primaryMicButton.classList.add("listening");
    ui.micButtonLabel.textContent = "Tap to Send";
    setStateChip("Recording", "listening");
    ui.liveSpeechText.textContent = "Recording... tap to send when finished.";
    ui.liveSpeechPreview.classList.remove("hidden");
    playListeningEarcon();
    mediaRecorder.start();
    startMicMeter(stream);
  } catch (_) {
    resetMicButtonUI();
    playErrorEarcon();
    appendChatMessage("assistant", "Microphone permission denied. Allow mic access or type below.");
  }
}

function startListening() {
  if (isSpeaking) return;

  if (isListening) {
    finishListeningGracefully();
    return;
  }

  if (sarvamSttEnabled && navigator.mediaDevices && window.MediaRecorder) {
    startSarvamRecording();
    return;
  }

  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!window.isSecureContext || !SpeechRec) {
    ui.httpContextWarning.classList.remove("hidden");
    playErrorEarcon();
    return;
  }

  clearVoiceTimers();
  accumulatedFinalTranscript = "";
  latestInterimTranscript = "";
  latestAlternatives = [];
  hasSubmittedCurrentSession = false;
  userStoppedManually = false;

  recognition = new SpeechRec();
  recognition.lang = SPEECH_LANG_MAP[activeLang] || "en-IN";
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.maxAlternatives = 5;

  recognition.onstart = () => {
    isListening = true;
    ui.primaryMicButton.classList.add("listening");
    ui.micButtonLabel.textContent = "Tap to Send";
    setStateChip("Listening", "listening");
    ui.liveSpeechText.textContent = "Listening... speak your full sentence.";
    ui.liveSpeechPreview.classList.remove("hidden");
    playListeningEarcon();
    startMicMeter();
  };

  recognition.onspeechstart = () => {
    setStateChip("Hearing you...", "listening");
  };

  recognition.onresult = (event) => {
    let finalChunk = "";
    let interimChunk = "";
    const altSet = new Set();

    for (let i = 0; i < event.results.length; i += 1) {
      const res = event.results[i];
      const topTranscript = res[0].transcript;
      if (res.isFinal) {
        finalChunk += `${topTranscript} `;
      } else {
        interimChunk += `${topTranscript} `;
      }
      if (i === event.results.length - 1) {
        for (let a = 0; a < res.length; a += 1) {
          const prefix = res.isFinal ? finalChunk.replace(`${topTranscript} `, "") : finalChunk;
          altSet.add(`${prefix} ${res[a].transcript}`.trim());
        }
      }
    }

    accumulatedFinalTranscript = finalChunk.trim();
    latestInterimTranscript = interimChunk.trim();
    latestAlternatives = Array.from(altSet).slice(0, 5);

    const liveText = getCombinedTranscript();
    if (liveText) {
      ui.liveSpeechText.textContent = `Hearing: "${liveText}"`;
      ui.liveSpeechPreview.classList.remove("hidden");
    }

    if (!userStoppedManually) {
      clearVoiceTimers();
      silenceTimeoutHandle = setTimeout(() => {
        finishListeningGracefully();
      }, SILENCE_SUBMIT_DELAY_MS);
    }
  };

  recognition.onerror = (event) => {
    if (event.error === "aborted") return;
    clearVoiceTimers();

    const partial = getCombinedTranscript();
    if (partial && !hasSubmittedCurrentSession) {
      submitCollectedTranscript();
      return;
    }

    hasSubmittedCurrentSession = true;
    resetMicButtonUI();
    playErrorEarcon();
    setStateChip("Mic Issue");

    const errorMessages = {
      "not-allowed": "Microphone permission is blocked. Allow mic access in your browser address bar, or type below.",
      "service-not-allowed": "Browser speech recognition was blocked. You can type or dictate with Wispr Flow below.",
      "audio-capture": "No active microphone detected. Check your device audio input settings.",
      "network": "Browser speech recognition needs an internet connection. Use the text box or quick buttons below.",
      "no-speech": "No speech detected. Tap Speak and talk clearly, or use a quick button.",
    };
    appendChatMessage("assistant", errorMessages[event.error] || `Voice error (${event.error}). Tap Speak again.`);
  };

  recognition.onend = () => {
    clearVoiceTimers();
    if (!hasSubmittedCurrentSession) {
      submitCollectedTranscript();
    } else {
      resetMicButtonUI();
    }
  };

  try {
    recognition.start();
  } catch (err) {
    resetMicButtonUI();
    playErrorEarcon();
    setStateChip("Mic Error");
    appendChatMessage("assistant", `Could not start microphone (${err.message}). Refresh and try again.`);
  }
}

function switchLedgerTab(tabName) {
  document.querySelectorAll(".ledger-tab-button").forEach((btn) => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  ui.billsTabPanel.classList.toggle("hidden", tabName !== "bills");
  ui.emisTabPanel.classList.toggle("hidden", tabName !== "emis");
  ui.statementsTabPanel.classList.toggle("hidden", tabName !== "statements");
}

function openModal(modalId) {
  const modal = document.getElementById(modalId);
  if (modal) modal.classList.remove("hidden");
}

function closeModal(modalId) {
  const modal = document.getElementById(modalId);
  if (modal) modal.classList.add("hidden");
}

ui.startExperienceButton.addEventListener("click", () => {
  ensureAudioContext();
  ui.launchSplashOverlay.classList.add("hidden");
  playListeningEarcon();
  const greeting = uiText("greeting");
  appendChatMessage("assistant", greeting);
  speakAloud(greeting, activeLang);
});

ui.languageTriggerButton.addEventListener("click", () => openModal("languageModalBackdrop"));

document.querySelectorAll(".language-option-row").forEach((row) => {
  row.addEventListener("click", () => {
    const chosen = row.dataset.lang || "en";
    applyLanguageSelectionUI(chosen);
    closeModal("languageModalBackdrop");
    loadHealthAndLedger();
    const confirmLines = {
      en: "Language set to Indian English.",
      hi: "भाषा हिंदी में बदल दी गई है।",
      te: "భాష తెలుగులోకి మార్చబడింది.",
    };
    const msg = confirmLines[chosen] || confirmLines.en;
    appendChatMessage("assistant", msg);
    speakAloud(msg, chosen);
  });
});

document.querySelectorAll(".ledger-tab-button").forEach((btn) => {
  btn.addEventListener("click", () => switchLedgerTab(btn.dataset.tab));
});

ui.quickActionPdfVault.addEventListener("click", () => openModal("pdfModalBackdrop"));
ui.openDiagnosticsButton.addEventListener("click", () => {
  renderDiagnosticsModal();
  openModal("diagnosticsModalBackdrop");
});

document.querySelectorAll(".prompt-chip").forEach((chip) => {
  chip.addEventListener("click", () => sendVoiceTurn(chip.dataset.prompt || ""));
});

ui.primaryMicButton.addEventListener("click", startListening);
ui.repeatVoiceButton.addEventListener("click", () => sendVoiceTurn("repeat"));
ui.askFamilyDockButton.addEventListener("click", () => sendVoiceTurn("ask my son"));

ui.confirmPaymentButton.addEventListener("click", async () => {
  if (!activeConfirmToken) return;
  const result = await postJson("/api/payment/confirm-tap", { session_id: SESSION_ID, confirm_token: activeConfirmToken });
  if (!result.ok) {
    playErrorEarcon();
    appendChatMessage("assistant", result.detail);
    return;
  }
  applyTurnResponse(result.data);
});

ui.cancelPaymentButton.addEventListener("click", () => sendVoiceTurn("cancel"));
ui.confirmAskFamilyButton.addEventListener("click", () => sendVoiceTurn("ask my son"));

ui.closeHandoffCardButton.addEventListener("click", () => dismissActiveHandoffCard(true));
ui.closeLargePrintButton.addEventListener("click", () => ui.largePrintReceiptCard.classList.add("hidden"));

ui.whatsappHandoffButton.addEventListener("click", () => {
  dismissActiveHandoffCard(true);
  appendChatMessage("assistant", uiText("whatsapp_opened"));
});

ui.copyUpiVpaButton.addEventListener("click", async () => {
  const vpa = ui.upiPayeeVpaText.textContent.trim();
  if (!vpa) return;
  try {
    await navigator.clipboard.writeText(vpa);
    ui.copyUpiVpaButton.textContent = "Copied";
    setTimeout(() => {
      ui.copyUpiVpaButton.textContent = "Copy ID";
    }, 2000);
  } catch (_) {}
});

ui.markDemoPaidButton.addEventListener("click", async () => {
  if (!activeHandoffEntity) return;
  const result = await postJson("/api/payment/complete-demo", {
    session_id: SESSION_ID,
    entity_type: activeHandoffEntity.entity_type,
    entity_id: activeHandoffEntity.entity_id,
    lang: activeLang,
  });
  const data = result.data;
  if (!result.ok) {
    playErrorEarcon();
    appendChatMessage("assistant", result.detail);
    return;
  }
  await dismissActiveHandoffCard(false);
  if (data.ledger) {
    renderLedgerDashboard(data.ledger);
  }
  appendChatMessage("assistant", data.spoken_confirmation);
  playDoneEarcon();
  speakAloud(data.spoken_confirmation, activeLang);
});

ui.commandInputForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const text = ui.commandTextInput.value;
  ui.commandTextInput.value = "";
  sendVoiceTurn(text);
});

document.querySelectorAll("[data-close-modal]").forEach((btn) => {
  btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
});

[
  ui.languageModalBackdrop,
  document.getElementById("addModalBackdrop"),
  document.getElementById("confirmModalBackdrop"),
  ui.pdfModalBackdrop,
  ui.diagnosticsModalBackdrop,
].forEach((backdrop) => {
  backdrop.addEventListener("click", (event) => {
    if (event.target === backdrop) {
      backdrop.classList.add("hidden");
    }
  });
});

ui.pdfUploadInput.addEventListener("change", () => {
  const file = ui.pdfUploadInput.files[0];
  ui.pdfDropzoneLabel.textContent = file ? file.name : "Choose Statement PDF";
});

ui.togglePasswordVisibility.addEventListener("click", () => {
  const isHidden = ui.pdfPasswordField.type === "password";
  ui.pdfPasswordField.type = isHidden ? "text" : "password";
  ui.togglePasswordVisibility.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");
});

async function finishStatementUnlock(result) {
  const data = result.data;
  ui.pdfPasswordField.value = "";
  ui.pdfStatusFeedback.classList.add("hidden");
  closeModal("pdfModalBackdrop");
  ui.largePrintReceiptCard.classList.remove("hidden");
  ui.downloadLargePrintButton.href = `/api/pdf/large-print/${data.statement_id}`;
  await loadHealthAndLedger();
  switchLedgerTab("statements");
  appendChatMessage("assistant", data.spoken_confirmation);
  speakAloud(data.spoken_confirmation, activeLang);
}

function showPdfError(result) {
  playErrorEarcon();
  ui.pdfStatusFeedback.classList.remove("hidden");
  ui.pdfStatusFeedback.textContent = `Error: ${result.detail}`;
}

ui.unlockPdfButton.addEventListener("click", async () => {
  const file = ui.pdfUploadInput.files[0];
  if (!file) {
    ui.pdfStatusFeedback.classList.remove("hidden");
    ui.pdfStatusFeedback.textContent = uiText("pick_file");
    return;
  }
  const formData = new FormData();
  formData.append("file", file);
  formData.append("password", ui.pdfPasswordField.value);
  formData.append("lang", activeLang);
  const result = await apiFetch("/api/pdf/upload", { method: "POST", body: formData });
  if (!result.ok) {
    showPdfError(result);
    return;
  }
  await finishStatementUnlock(result);
});

ui.loadSampleLockedButton.addEventListener("click", async () => {
  const formData = new FormData();
  formData.append("password", ui.pdfPasswordField.value || "HARI4821");
  formData.append("lang", activeLang);
  const result = await apiFetch("/api/pdf/load-sample-locked", { method: "POST", body: formData });
  if (!result.ok) {
    showPdfError(result);
    return;
  }
  await finishStatementUnlock(result);
});

ui.resetDemoButton.addEventListener("click", async () => {
  const result = await postJson("/api/session/reset", { lang: activeLang });
  if (!result.ok) {
    playErrorEarcon();
    appendChatMessage("assistant", result.detail);
    return;
  }
  await dismissActiveHandoffCard(false);
  stopConfirmCountdown();
  ui.paymentConfirmSheet.classList.add("hidden");
  ui.largePrintReceiptCard.classList.add("hidden");
  activeConfirmToken = null;
  renderLedgerDashboard(result.data.ledger);
  appendChatMessage("assistant", result.data.spoken_confirmation);
  speakAloud(result.data.spoken_confirmation, activeLang);
});

if (!navigator.cookieEnabled) {
  ui.cookieWarning.classList.remove("hidden");
}

if (!window.isSecureContext) {
  ui.httpContextWarning.classList.remove("hidden");
}

loadHealthAndLedger();