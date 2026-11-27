const SESSION_ID = `session-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
const SPEECH_LANG_MAP = { en: "en-IN", hi: "hi-IN", te: "te-IN" };

let activeLang = "en";
let audioContext = null;
let recognition = null;
let isListening = false;
let isSpeaking = false;
let activeConfirmToken = null;
let activeAudioElement = null;

const elements = {
  startSplash: document.getElementById("startSplash"),
  startAppButton: document.getElementById("startAppButton"),
  sampleDataBadge: document.getElementById("sampleDataBadge"),
  dependencyStatusBar: document.getElementById("dependencyStatusBar"),
  httpWarningBanner: document.getElementById("httpWarningBanner"),
  fsmStatePill: document.getElementById("fsmStatePill"),
  heardTranscript: document.getElementById("heardTranscript"),
  spokenOutput: document.getElementById("spokenOutput"),
  confirmTwinPanel: document.getElementById("confirmTwinPanel"),
  confirmPayButton: document.getElementById("confirmPayButton"),
  confirmCancelButton: document.getElementById("confirmCancelButton"),
  confirmFamilyButton: document.getElementById("confirmFamilyButton"),
  handoffPanel: document.getElementById("handoffPanel"),
  handoffSummary: document.getElementById("handoffSummary"),
  handoffNotice: document.getElementById("handoffNotice"),
  upiLaunchLink: document.getElementById("upiLaunchLink"),
  whatsappShareLink: document.getElementById("whatsappShareLink"),
  largePrintReadyPanel: document.getElementById("largePrintReadyPanel"),
  downloadLargePrintLink: document.getElementById("downloadLargePrintLink"),
  fallbackCardsPanel: document.getElementById("fallbackCardsPanel"),
  fallbackCardsList: document.getElementById("fallbackCardsList"),
  micButton: document.getElementById("micButton"),
  repeatButton: document.getElementById("repeatButton"),
  askFamilyButton: document.getElementById("askFamilyButton"),
  textCommandForm: document.getElementById("textCommandForm"),
  textCommandInput: document.getElementById("textCommandInput"),
  smsSenderInput: document.getElementById("smsSenderInput"),
  smsTextInput: document.getElementById("smsTextInput"),
  checkScamButton: document.getElementById("checkScamButton"),
  scamResultBox: document.getElementById("scamResultBox"),
  pdfDrawer: document.getElementById("pdfDrawer"),
  pdfFileInput: document.getElementById("pdfFileInput"),
  pdfPasswordInput: document.getElementById("pdfPasswordInput"),
  uploadPdfButton: document.getElementById("uploadPdfButton"),
  loadSamplePdfButton: document.getElementById("loadSamplePdfButton"),
  pdfResultBox: document.getElementById("pdfResultBox"),
};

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

function playTone(freqStart, freqEnd, durationSec, type = "sine") {
  ensureAudioContext();
  if (!audioContext) return;
  const osc = audioContext.createOscillator();
  const gain = audioContext.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freqStart, audioContext.currentTime);
  osc.frequency.linearRampToValueAtTime(freqEnd, audioContext.currentTime + durationSec);
  gain.gain.setValueAtTime(0.16, audioContext.currentTime);
  gain.gain.exponentialRampToValueAtTime(0.001, audioContext.currentTime + durationSec);
  osc.connect(gain);
  gain.connect(audioContext.destination);
  osc.start();
  osc.stop(audioContext.currentTime + durationSec);
}

function playListeningEarcon() {
  playTone(440, 660, 0.18, "sine");
}

function playDoneEarcon() {
  playTone(520, 780, 0.22, "triangle");
}

function playErrorEarcon() {
  playTone(260, 180, 0.28, "sawtooth");
}

function stopRecognitionImmediately() {
  if (recognition && isListening) {
    try {
      recognition.abort();
    } catch (_) {}
  }
  isListening = false;
  elements.micButton.classList.remove("listening");
  elements.micButton.textContent = "TAP TO SPEAK";
}

async function speakAloud(text, lang) {
  stopRecognitionImmediately();
  isSpeaking = true;
  elements.micButton.disabled = true;

  if (activeAudioElement) {
    activeAudioElement.pause();
    activeAudioElement = null;
  }
  if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }

  let playedServerAudio = false;
  try {
    const res = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, lang }),
    });
    if (res.ok) {
      const data = await res.json();
      if (data.provider === "edge-tts" && data.audio_base64) {
        updateTtsStatus("edge-tts (Indian neural)");
        await new Promise((resolve) => {
          const audio = new Audio(`data:audio/mp3;base64,${data.audio_base64}`);
          activeAudioElement = audio;
          audio.onended = resolve;
          audio.onerror = resolve;
          audio.play().catch(resolve);
        });
        playedServerAudio = true;
      } else {
        updateTtsStatus(`Browser fallback (${data.fallback_reason || "offline"})`);
      }
    }
  } catch (_) {
    updateTtsStatus("Browser fallback (network unavailable)");
  }

  if (!playedServerAudio && "speechSynthesis" in window) {
    await new Promise((resolve) => {
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = SPEECH_LANG_MAP[lang] || "en-IN";
      utter.rate = 0.9;
      utter.onend = resolve;
      utter.onerror = resolve;
      window.speechSynthesis.speak(utter);
    });
  }

  isSpeaking = false;
  elements.micButton.disabled = false;
}

let lastDependencySummary = "";
function updateTtsStatus(ttsLabel) {
  elements.dependencyStatusBar.textContent = `${lastDependencySummary} | TTS: ${ttsLabel}`;
}

async function loadHealthAndLedger() {
  try {
    const [healthRes, ledgerRes] = await Promise.all([fetch("/health"), fetch("/api/ledger")]);
    if (healthRes.ok) {
      const h = await healthRes.json();
      const sttAvailable = Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);
      const sttLabel = !window.isSecureContext
        ? "Mic disabled (HTTP)"
        : sttAvailable
        ? `Web Speech (${SPEECH_LANG_MAP[activeLang]})`
        : "Browser STT unavailable";
      lastDependencySummary = `STT: ${sttLabel} | Sarvam: ${h.dependencies.sarvam_api}`;
      updateTtsStatus("edge-tts / fallback");
      elements.sampleDataBadge.classList.toggle("hidden", !h.is_sample_data);
    }
    if (ledgerRes.ok) {
      const ledger = await ledgerRes.json();
      renderFallbackCards(ledger.bills || []);
    }
  } catch (_) {
    elements.dependencyStatusBar.textContent = "Backend unreachable. Check Docker container.";
  }
}

function renderFallbackCards(bills) {
  elements.fallbackCardsList.innerHTML = "";
  bills.slice(0, 3).forEach((bill) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "fallback-card-button";
    btn.textContent = `${bill.biller_name} — Rs.${bill.total_due} (Due ${bill.due_date})`;
    btn.addEventListener("click", () => sendVoiceTurn(`What is my ${bill.biller_key} bill?`));
    elements.fallbackCardsList.appendChild(btn);
  });
}

async function sendVoiceTurn(transcriptText) {
  const trimmed = transcriptText.trim();
  if (!trimmed) return;

  elements.heardTranscript.textContent = `Heard: "${trimmed}"`;
  elements.fsmStatePill.textContent = "PROCESSING";

  try {
    const res = await fetch("/api/voice/turn", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        session_id: SESSION_ID,
        text: trimmed,
        lang: activeLang,
      }),
    });
    const data = await res.json();
    applyTurnResponse(data);
  } catch (_) {
    playErrorEarcon();
    elements.spokenOutput.textContent = "Could not reach SpeakOut server. Please try again.";
  }
}

function applyTurnResponse(data) {
  elements.fsmStatePill.textContent = data.state || "IDLE";
  elements.spokenOutput.textContent = data.display_text || "";
  elements.sampleDataBadge.classList.toggle("hidden", !data.is_sample_data);

  elements.confirmTwinPanel.classList.toggle("hidden", !data.requires_confirm_twin);
  activeConfirmToken = data.confirm_token || null;

  if (data.handoff) {
    elements.handoffPanel.classList.remove("hidden");
    elements.handoffSummary.textContent = `${data.handoff.biller_name} — Rs.${data.handoff.amount} (${data.handoff.amount_type})`;
    elements.handoffNotice.textContent = `${data.handoff.mode_notice} ${data.handoff.ios_notice}`;
    elements.upiLaunchLink.href = data.handoff.upi_uri;
    elements.upiLaunchLink.classList.remove("hidden");
    elements.whatsappShareLink.classList.add("hidden");
  } else if (data.whatsapp_url) {
    elements.handoffPanel.classList.remove("hidden");
    elements.handoffSummary.textContent = "Family Approval Ready on WhatsApp";
    elements.handoffNotice.textContent = "Tap below to open WhatsApp with the pre-filled bill summary.";
    elements.upiLaunchLink.classList.add("hidden");
    elements.whatsappShareLink.href = data.whatsapp_url;
    elements.whatsappShareLink.classList.remove("hidden");
  } else {
    elements.handoffPanel.classList.add("hidden");
  }

  if (data.statement_id) {
    elements.largePrintReadyPanel.classList.remove("hidden");
    elements.downloadLargePrintLink.href = `/api/pdf/large-print/${data.statement_id}`;
  } else {
    elements.largePrintReadyPanel.classList.add("hidden");
  }

  if (data.open_file_picker) {
    elements.pdfDrawer.open = true;
  }

  if (data.show_fallback_cards) {
    elements.fallbackCardsPanel.classList.remove("hidden");
    playErrorEarcon();
  } else {
    playDoneEarcon();
  }

  speakAloud(data.spoken_text, data.lang || activeLang);
}

function startListening() {
  if (isSpeaking) return;
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!window.isSecureContext || !SpeechRec) {
    elements.httpWarningBanner.classList.remove("hidden");
    elements.fallbackCardsPanel.classList.remove("hidden");
    playErrorEarcon();
    return;
  }

  if (isListening) {
    stopRecognitionImmediately();
    return;
  }

  recognition = new SpeechRec();
  recognition.lang = SPEECH_LANG_MAP[activeLang] || "en-IN";
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;

  recognition.onstart = () => {
    isListening = true;
    elements.micButton.classList.add("listening");
    elements.micButton.textContent = "LISTENING... TAP TO STOP";
    elements.fsmStatePill.textContent = "LISTENING";
    playListeningEarcon();
  };

  recognition.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    stopRecognitionImmediately();
    sendVoiceTurn(transcript);
  };

  recognition.onerror = () => {
    stopRecognitionImmediately();
    playErrorEarcon();
    elements.spokenOutput.textContent = "I could not hear clearly. Tap to speak again or use the cards below.";
    elements.fallbackCardsPanel.classList.remove("hidden");
  };

  recognition.onend = () => {
    if (isListening) {
      stopRecognitionImmediately();
    }
  };

  recognition.start();
}

elements.startAppButton.addEventListener("click", () => {
  ensureAudioContext();
  elements.startSplash.classList.add("hidden");
  playListeningEarcon();
  const greeting = "SpeakOut is ready. Tap the big yellow button and ask about your bills or EMIs.";
  elements.spokenOutput.textContent = greeting;
  speakAloud(greeting, activeLang);
});

document.querySelectorAll(".lang-button").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".lang-button").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    activeLang = btn.dataset.lang;
    loadHealthAndLedger();
  });
});

elements.micButton.addEventListener("click", startListening);
elements.repeatButton.addEventListener("click", () => sendVoiceTurn("repeat"));
elements.askFamilyButton.addEventListener("click", () => sendVoiceTurn("ask my son"));

elements.confirmPayButton.addEventListener("click", async () => {
  if (!activeConfirmToken) return;
  const res = await fetch("/api/payment/confirm-tap", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: SESSION_ID, confirm_token: activeConfirmToken }),
  });
  const data = await res.json();
  applyTurnResponse(data);
});

elements.confirmCancelButton.addEventListener("click", () => sendVoiceTurn("cancel"));
elements.confirmFamilyButton.addEventListener("click", () => sendVoiceTurn("ask my son"));

elements.textCommandForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = elements.textCommandInput.value;
  elements.textCommandInput.value = "";
  sendVoiceTurn(text);
});

elements.checkScamButton.addEventListener("click", async () => {
  const text = elements.smsTextInput.value.trim();
  if (!text) return;
  const res = await fetch("/api/scam/check", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      text,
      sender_header: elements.smsSenderInput.value.trim(),
    }),
  });
  const data = await res.json();
  elements.scamResultBox.classList.remove("hidden");
  elements.scamResultBox.textContent = `${data.verdict} (Score: ${data.risk_score}/100) — ${data.reasons.join("; ")}`;
  speakAloud(data.spoken_warning, activeLang);
});

elements.uploadPdfButton.addEventListener("click", async () => {
  const file = elements.pdfFileInput.files[0];
  if (!file) {
    elements.pdfResultBox.classList.remove("hidden");
    elements.pdfResultBox.textContent = "Please choose a PDF file first.";
    return;
  }
  const formData = new FormData();
  formData.append("file", file);
  formData.append("password", elements.pdfPasswordInput.value);

  const res = await fetch("/api/pdf/upload", { method: "POST", body: formData });
  const data = await res.json();
  elements.pdfResultBox.classList.remove("hidden");
  if (!res.ok) {
    playErrorEarcon();
    elements.pdfResultBox.textContent = `Error: ${data.detail}`;
    speakAloud(data.detail, activeLang);
    return;
  }
  elements.pdfResultBox.textContent = `Unlocked ${data.biller_name} (${data.period_label}): Total Rs.${data.total_due}, ${data.emis_found} EMIs parsed.`;
  elements.largePrintReadyPanel.classList.remove("hidden");
  elements.downloadLargePrintLink.href = `/api/pdf/large-print/${data.statement_id}`;
  await loadHealthAndLedger();
  speakAloud(`Statement unlocked for ${data.biller_name}. Total due is ${data.total_due} rupees.`, activeLang);
});

elements.loadSamplePdfButton.addEventListener("click", async () => {
  const formData = new FormData();
  formData.append("password", elements.pdfPasswordInput.value || "HARI4821");
  const res = await fetch("/api/pdf/load-sample-locked", { method: "POST", body: formData });
  const data = await res.json();
  elements.pdfResultBox.classList.remove("hidden");
  if (!res.ok) {
    playErrorEarcon();
    elements.pdfResultBox.textContent = `Error: ${data.detail}`;
    return;
  }
  elements.pdfResultBox.textContent = `Sample Locked PDF unlocked (password: HARI4821). Total due updated to Rs.${data.total_due}.`;
  elements.largePrintReadyPanel.classList.remove("hidden");
  elements.downloadLargePrintLink.href = `/api/pdf/large-print/${data.statement_id}`;
  await loadHealthAndLedger();
  speakAloud(`Sample locked HDFC statement unlocked. Total due is ${data.total_due} rupees.`, activeLang);
});

if (!window.isSecureContext) {
  elements.httpWarningBanner.classList.remove("hidden");
  elements.fallbackCardsPanel.classList.remove("hidden");
}

loadHealthAndLedger();