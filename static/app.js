const SESSION_ID = `session-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
const SPEECH_LANG_MAP = { en: "en-IN", hi: "hi-IN", te: "te-IN" };
const LANGUAGE_SHORT_LABELS = { en: "English", hi: "हिंदी", te: "తెలుగు" };
const LANGUAGE_SUBTITLES = {
  en: 'Indian English • Say "Switch to Hindi" or "Telugu" anytime',
  hi: 'हिंदी / Hinglish • भाषा बदलने के लिए "Switch to English" बोलें',
  te: 'తెలుగు / Tenglish • భాష మార్చడానికి "Switch to English" అనండి',
};
const BBPS_IDENTIFIER_LABELS = {
  CREDIT_CARD: "Last 4 Digits of Credit Card",
  LOAN: "Last 4 Digits of Loan Account Number",
  UTILITY: "Last 4 Digits of Consumer / Mobile Number",
};
const SILENCE_SUBMIT_DELAY_MS = 2200;
const STOP_FLUSH_FALLBACK_MS = 1400;

let activeLang = "en";
let activeBbpsCategory = "CREDIT_CARD";
let bbpsBillerCatalog = [];
let highlightedEntityKey = null;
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
  bbps: "Demo billers (fixed sample amounts)",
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
  quickActionLinkBill: document.getElementById("quickActionLinkBill"),
  quickActionScamCheck: document.getElementById("quickActionScamCheck"),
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
  bbpsModalBackdrop: document.getElementById("bbpsModalBackdrop"),
  bbpsBillerSelect: document.getElementById("bbpsBillerSelect"),
  bbpsIdentifierLabel: document.getElementById("bbpsIdentifierLabel"),
  bbpsMobileInput: document.getElementById("bbpsMobileInput"),
  bbpsLast4Input: document.getElementById("bbpsLast4Input"),
  fetchBbpsBillButton: document.getElementById("fetchBbpsBillButton"),
  bbpsFetchFeedback: document.getElementById("bbpsFetchFeedback"),
  scamModalBackdrop: document.getElementById("scamModalBackdrop"),
  smsSenderField: document.getElementById("smsSenderField"),
  smsMessageField: document.getElementById("smsMessageField"),
  runScamCheckButton: document.getElementById("runScamCheckButton"),
  scamVerdictCard: document.getElementById("scamVerdictCard"),
  scamVerdictPill: document.getElementById("scamVerdictPill"),
  scamScoreText: document.getElementById("scamScoreText"),
  scamRiskMeterFill: document.getElementById("scamRiskMeterFill"),
  scamReasonsList: document.getElementById("scamReasonsList"),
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
  scam_not_a_score: {
    en: "Not a safety rating: SpeakOut never calls a message safe.",
    hi: "यह सुरक्षा रेटिंग नहीं है: स्पीकआउट किसी संदेश को कभी सुरक्षित नहीं कहता।",
    te: "ఇది భద్రతా రేటింగ్ కాదు: స్పీక్‌అవుట్ ఏ సందేశాన్నీ సురక్షితమని చెప్పదు.",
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
      const detail = data && typeof data.detail === "string" ? data.detail : friendlyStatus(res.status);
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
    ["Demo Billers", statusSnapshot.bbps],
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

function getBillerInitials(name) {
  return name
    .split(" ")
    .slice(0, 2)
    .map((w) => w[0] || "")
    .join("")
    .toUpperCase();
}

function renderLedgerDashboard(ledger) {
  const bills = ledger.bills || [];
  const cardEmis = ledger.card_emis || [];
  const loanEmis = ledger.loan_emis || [];
  const statements = ledger.statements || [];
  const summary = ledger.summary || {};

  ui.heroTotalDueAmount.textContent = formatINR(summary.total_cycle_due || 0);
  ui.heroBreakdownText.textContent = summary.breakdown_text || "";
  ui.heroBillsCount.textContent = String(summary.unpaid_bill_count ?? bills.length);
  ui.heroEmisCount.textContent = String(summary.emi_count ?? cardEmis.length + loanEmis.length);
  ui.heroNextDueDate.textContent = summary.next_due_date || "None";

  ui.billsCountBadge.textContent = String(summary.bill_count ?? bills.length);
  ui.emisCountBadge.textContent = String(summary.emi_count ?? cardEmis.length + loanEmis.length);
  ui.statementsCountBadge.textContent = String(summary.statement_count ?? statements.length);

  ui.activeBillsContainer.innerHTML = "";
  bills.forEach((bill) => {
    const isPaid = bill.status === "PAID";
    const linkedEmiCount = cardEmis.filter((e) => e.card_bill_id === bill.id).length;
    const card = document.createElement("div");
    card.className = `bill-row-card${isPaid ? " settled" : ""}${highlightedEntityKey === `bill:${bill.biller_key}` ? " newly-linked" : ""}`;

    const top = document.createElement("div");
    top.className = "row-card-top";

    const identity = document.createElement("div");
    identity.className = "row-card-identity";
    const avatar = document.createElement("span");
    avatar.className = `biller-avatar ${bill.bill_type === "UTILITY" ? "utility" : ""}`;
    avatar.textContent = getBillerInitials(bill.biller_name);

    const info = document.createElement("div");
    const title = document.createElement("div");
    title.className = "row-title";
    title.textContent = bill.biller_name;
    const meta = document.createElement("div");
    meta.className = "row-meta";
    meta.textContent = `Ending ${bill.account_last4} • Due ${bill.due_date}`;
    info.appendChild(title);
    info.appendChild(meta);
    identity.appendChild(avatar);
    identity.appendChild(info);

    const amtBlock = document.createElement("div");
    amtBlock.className = "row-amount-block";
    const amt = document.createElement("div");
    amt.className = "row-amount";
    amt.textContent = formatINR(bill.total_due);
    const sub = document.createElement("div");
    sub.className = "row-amount-sub";
    sub.textContent = isPaid
      ? "Paid this cycle"
      : bill.bill_type === "CREDIT_CARD"
      ? `Min due ${formatINR(bill.min_due)}`
      : "Full bill due";
    amtBlock.appendChild(amt);
    amtBlock.appendChild(sub);

    top.appendChild(identity);
    top.appendChild(amtBlock);

    const actions = document.createElement("div");
    actions.className = "row-card-actions";

    const tag = document.createElement("span");
    tag.className = `tag-pill ${isPaid ? "tag-success" : linkedEmiCount > 0 ? "tag-info" : "tag-warning"}`;
    tag.textContent = isPaid
      ? "Paid"
      : linkedEmiCount > 0
      ? `Includes ${linkedEmiCount} card EMIs`
      : bill.bill_type === "CREDIT_CARD"
      ? "Credit Card Bill"
      : "Utility Bill";

    const btnGroup = document.createElement("div");
    btnGroup.className = "row-action-buttons";

    const askBtn = document.createElement("button");
    askBtn.type = "button";
    askBtn.className = "mini-btn-outline";
    askBtn.textContent = "Read Aloud";
    askBtn.addEventListener("click", () => sendVoiceTurn(`What is my ${bill.biller_key} bill?`));
    btnGroup.appendChild(askBtn);

    if (!isPaid) {
      const payBtn = document.createElement("button");
      payBtn.type = "button";
      payBtn.className = "mini-btn-primary";
      payBtn.textContent = "Pay Now";
      payBtn.addEventListener("click", () => sendVoiceTurn(`Pay my ${bill.biller_key} bill`));
      btnGroup.appendChild(payBtn);
    }

    actions.appendChild(tag);
    actions.appendChild(btnGroup);

    card.appendChild(top);
    card.appendChild(actions);
    ui.activeBillsContainer.appendChild(card);
  });

  ui.activeEmisContainer.innerHTML = "";
  const combinedEmis = [
    ...cardEmis.map((e) => ({
      kind: "CARD_EMI",
      highlightKey: `card_emi:${e.id}`,
      isPaid: e.card_status === "PAID",
      title: e.merchant_name,
      subtitle: `Inside ${e.biller_name} (••${e.account_last4})`,
      monthly: e.monthly_amount,
      paid: e.paid_months,
      total: e.total_months,
      remaining: e.remaining_months,
      dueDate: e.due_date,
      queryText: `How many months left on my ${e.merchant_name} EMI?`,
      payText: `Pay ${e.merchant_name}`,
    })),
    ...loanEmis.map((l) => ({
      kind: "LOAN_EMI",
      highlightKey: `loan:${l.id}`,
      isPaid: l.status === "PAID",
      title: l.item_name,
      subtitle: `Standalone Loan • ${l.lender_name}`,
      monthly: l.monthly_amount,
      paid: l.paid_months,
      total: l.total_months,
      remaining: l.remaining_months,
      dueDate: l.due_date,
      queryText: `How many months left on my ${l.item_name} EMI?`,
      payText: `Pay ${l.lender_name}`,
    })),
  ];

  combinedEmis.forEach((emi) => {
    const card = document.createElement("div");
    card.className = `emi-row-card${emi.isPaid ? " settled" : ""}${highlightedEntityKey === emi.highlightKey ? " newly-linked" : ""}`;

    const top = document.createElement("div");
    top.className = "row-card-top";

    const identity = document.createElement("div");
    identity.className = "row-card-identity";
    const avatar = document.createElement("span");
    avatar.className = `biller-avatar ${emi.kind === "LOAN_EMI" ? "loan" : ""}`;
    avatar.textContent = getBillerInitials(emi.title);

    const info = document.createElement("div");
    const title = document.createElement("div");
    title.className = "row-title";
    title.textContent = emi.title;
    const meta = document.createElement("div");
    meta.className = "row-meta";
    meta.textContent = emi.subtitle;
    info.appendChild(title);
    info.appendChild(meta);
    identity.appendChild(avatar);
    identity.appendChild(info);

    const amtBlock = document.createElement("div");
    amtBlock.className = "row-amount-block";
    const amt = document.createElement("div");
    amt.className = "row-amount";
    amt.textContent = `${formatINR(emi.monthly)}/mo`;
    const sub = document.createElement("div");
    sub.className = "row-amount-sub";
    sub.textContent = emi.isPaid ? "Paid this cycle" : `Due ${emi.dueDate}`;
    amtBlock.appendChild(amt);
    amtBlock.appendChild(sub);

    top.appendChild(identity);
    top.appendChild(amtBlock);
    card.appendChild(top);

    const progress = document.createElement("div");
    progress.className = "emi-progress-block";
    const labels = document.createElement("div");
    labels.className = "emi-progress-labels";
    const leftLabel = document.createElement("span");
    const rightLabel = document.createElement("span");
    const pct = emi.total && emi.paid != null ? Math.min(100, Math.round((emi.paid / emi.total) * 100)) : 0;

    if (emi.remaining == null || !emi.total) {
      leftLabel.textContent = "Tenure not listed in statement";
      rightLabel.textContent = "Check statement";
    } else {
      leftLabel.textContent = `${emi.paid} of ${emi.total} instalments paid`;
      rightLabel.textContent = `${emi.remaining} months left`;
    }
    labels.appendChild(leftLabel);
    labels.appendChild(rightLabel);

    const track = document.createElement("div");
    track.className = "emi-progress-track";
    const fill = document.createElement("div");
    fill.className = "emi-progress-fill";
    fill.style.width = `${pct}%`;
    track.appendChild(fill);

    progress.appendChild(labels);
    progress.appendChild(track);
    card.appendChild(progress);

    const actions = document.createElement("div");
    actions.className = "row-card-actions";
    const tag = document.createElement("span");
    tag.className = `tag-pill ${emi.isPaid ? "tag-success" : emi.kind === "LOAN_EMI" ? "tag-warning" : "tag-info"}`;
    tag.textContent = emi.isPaid
      ? "Paid this cycle"
      : emi.kind === "LOAN_EMI"
      ? "Standalone Loan EMI"
      : "Included in Card Bill";

    const btnGroup = document.createElement("div");
    btnGroup.className = "row-action-buttons";

    const askBtn = document.createElement("button");
    askBtn.type = "button";
    askBtn.className = "mini-btn-outline";
    askBtn.textContent = "Read Aloud";
    askBtn.addEventListener("click", () => sendVoiceTurn(emi.queryText));
    btnGroup.appendChild(askBtn);

    if (!emi.isPaid) {
      const payBtn = document.createElement("button");
      payBtn.type = "button";
      payBtn.className = "mini-btn-primary";
      payBtn.textContent = "Pay";
      payBtn.addEventListener("click", () => sendVoiceTurn(emi.payText));
      btnGroup.appendChild(payBtn);
    }

    actions.appendChild(tag);
    actions.appendChild(btnGroup);
    card.appendChild(actions);

    ui.activeEmisContainer.appendChild(card);
  });

  ui.savedStatementsContainer.innerHTML = "";
  statements.forEach((stmt) => {
    const card = document.createElement("div");
    card.className = "statement-row-card";

    const top = document.createElement("div");
    top.className = "row-card-top";

    const info = document.createElement("div");
    const title = document.createElement("div");
    title.className = "row-title";
    title.textContent = `${stmt.biller_name} (${stmt.period_label})`;
    const meta = document.createElement("div");
    meta.className = "row-meta";
    meta.textContent = `Card ••${stmt.account_last4} • Due ${stmt.due_date} • ${(stmt.transactions || []).length} transactions`;
    info.appendChild(title);
    info.appendChild(meta);

    const amt = document.createElement("div");
    amt.className = "row-amount";
    amt.textContent = formatINR(stmt.total_due);

    top.appendChild(info);
    top.appendChild(amt);

    const actions = document.createElement("div");
    actions.className = "row-card-actions";
    const badge = document.createElement("span");
    badge.className = `tag-pill ${stmt.is_sample ? "tag-info" : "tag-success"}`;
    badge.textContent = stmt.is_sample ? "Seeded Demo Statement" : "Unlocked Bank PDF";

    const dl = document.createElement("a");
    dl.className = "mini-btn-primary";
    dl.href = `/api/pdf/large-print/${stmt.id}`;
    dl.target = "_blank";
    dl.rel = "noopener";
    dl.textContent = "Download 22pt PDF";

    actions.appendChild(badge);
    actions.appendChild(dl);
    card.appendChild(top);
    card.appendChild(actions);
    ui.savedStatementsContainer.appendChild(card);
  });
}

function populateBbpsBillerSelect(category) {
  activeBbpsCategory = category;
  document.querySelectorAll(".bbps-category-tab").forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.category === category);
  });
  ui.bbpsIdentifierLabel.textContent =
    BBPS_IDENTIFIER_LABELS[category] || "Last 4 Digits of Account";

  const filtered = bbpsBillerCatalog.filter((item) => item.category === category);
  ui.bbpsBillerSelect.innerHTML = "";
  filtered.forEach((biller) => {
    const opt = document.createElement("option");
    opt.value = biller.biller_key;
    opt.textContent = biller.biller_name;
    ui.bbpsBillerSelect.appendChild(opt);
  });
}

async function loadHealthAndLedger() {
  const [healthRes, ledgerRes, billersRes] = await Promise.all([
    apiFetch("/health"),
    apiFetch("/api/ledger"),
    apiFetch("/api/bbps/billers"),
  ]);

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
    statusSnapshot.bbps = (h.dependencies && h.dependencies.demo_billers_mode) || "Demo billers (fixed sample amounts)";
    statusSnapshot.sarvam = (h.dependencies && h.dependencies.sarvam_api) || "Key not set";
    statusSnapshot.timezone = h.timezone;
  } else {
    statusSnapshot.stt = healthRes.detail;
  }

  if (ledgerRes.ok) {
    statusSnapshot.ledgerMode = ledgerRes.data.is_sample_data
      ? "Private session: sample data"
      : "Private session: contains an uploaded statement";
    renderLedgerDashboard(ledgerRes.data);
  } else {
    statusSnapshot.ledgerMode = ledgerRes.detail;
  }

  if (billersRes.ok) {
    bbpsBillerCatalog = billersRes.data.billers || [];
    populateBbpsBillerSelect(activeBbpsCategory);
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

document.querySelectorAll(".bbps-category-tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    ui.bbpsFetchFeedback.classList.add("hidden");
    populateBbpsBillerSelect(tab.dataset.category);
  });
});

ui.quickActionLinkBill.addEventListener("click", () => {
  ui.bbpsFetchFeedback.classList.add("hidden");
  populateBbpsBillerSelect("CREDIT_CARD");
  openModal("bbpsModalBackdrop");
});

ui.quickActionScamCheck.addEventListener("click", () => openModal("scamModalBackdrop"));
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
  ui.bbpsModalBackdrop,
  ui.scamModalBackdrop,
  ui.pdfModalBackdrop,
  ui.diagnosticsModalBackdrop,
].forEach((backdrop) => {
  backdrop.addEventListener("click", (event) => {
    if (event.target === backdrop) {
      backdrop.classList.add("hidden");
    }
  });
});

ui.fetchBbpsBillButton.addEventListener("click", async () => {
  const biller_key = ui.bbpsBillerSelect.value;
  const mobile_number = ui.bbpsMobileInput.value.trim();
  const identifier_last4 = ui.bbpsLast4Input.value.trim();

  if (!/^[6-9]\d{9}$/.test(mobile_number)) {
    ui.bbpsFetchFeedback.classList.remove("hidden");
    ui.bbpsFetchFeedback.textContent = "Enter a valid 10-digit Indian mobile number starting with 6-9.";
    return;
  }
  if (!/^\d{4}$/.test(identifier_last4)) {
    ui.bbpsFetchFeedback.classList.remove("hidden");
    ui.bbpsFetchFeedback.textContent = "Enter the exact 4 digits of your card or account number.";
    return;
  }

  const result = await postJson("/api/bbps/fetch-bill", { biller_key, mobile_number, identifier_last4, lang: activeLang });
  const data = result.data;
  if (!result.ok) {
    playErrorEarcon();
    ui.bbpsFetchFeedback.classList.remove("hidden");
    ui.bbpsFetchFeedback.textContent = `Error: ${result.detail}`;
    return;
  }

  ui.bbpsMobileInput.value = "";
  ui.bbpsLast4Input.value = "";
  ui.bbpsFetchFeedback.classList.add("hidden");
  closeModal("bbpsModalBackdrop");

  if (data.entity_kind === "loan_emi" && data.loan) {
    highlightedEntityKey = `loan:${data.loan.id}`;
    switchLedgerTab("emis");
  } else {
    highlightedEntityKey = `bill:${data.bill.biller_key}`;
    switchLedgerTab("bills");
  }

  await loadHealthAndLedger();
  setTimeout(() => {
    highlightedEntityKey = null;
  }, 4000);

  appendChatMessage("assistant", data.spoken_confirmation);
  playDoneEarcon();
  speakAloud(data.spoken_confirmation, activeLang);
});

ui.runScamCheckButton.addEventListener("click", async () => {
  const text = ui.smsMessageField.value.trim();
  if (!text) return;
  const result = await postJson("/api/scam/check", {
    text,
    sender_header: ui.smsSenderField.value.trim(),
    lang: activeLang,
  });
  if (!result.ok) {
    playErrorEarcon();
    appendChatMessage("assistant", result.detail);
    return;
  }
  const data = result.data;
  const isRed = data.verdict_key === "red";
  ui.scamVerdictPill.textContent = data.verdict;
  ui.scamVerdictPill.className = `tag-pill ${isRed ? "tag-danger" : "tag-warning"}`;
  // A "risk score" only makes sense when red flags were found. Otherwise say plainly that nothing was proven.
  ui.scamScoreText.textContent = isRed ? `Risk: ${data.risk_score}/100` : uiText("scam_not_a_score");
  ui.scamRiskMeterFill.className = `risk-bar-fill ${isRed ? "risk-high" : "risk-medium"}`;
  ui.scamRiskMeterFill.style.width = `${isRed ? Math.max(8, data.risk_score) : 35}%`;
  ui.scamReasonsList.innerHTML = "";
  (data.reasons || []).forEach((reason) => {
    const li = document.createElement("li");
    li.textContent = reason;
    ui.scamReasonsList.appendChild(li);
  });
  ui.scamVerdictCard.classList.remove("hidden");
  appendChatMessage("assistant", data.spoken_warning);
  speakAloud(data.spoken_warning, activeLang);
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