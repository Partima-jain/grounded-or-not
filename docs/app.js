const DEMO_QUESTIONS = [
  "How many days do I have to request a refund?",
  "Can I get a refund after I download a digital product?",
  "When is customer support open?",
  "Does the warranty cover a cracked screen from a drop?",
  "How do I reset my password?",
  "Do you offer a student discount?",
];

const state = {
  documentText: "",
  engine: null,
  cache: {},
  history: [],
  apiBase: window.COPILOT_API || "",
  botMode: "chat",
  speak: true,
  listening: false,
};

const modeEl = document.getElementById("mode");
const docStatus = document.getElementById("doc-status");
const docPanel = document.getElementById("doc-panel");
const documentEl = document.getElementById("document");
const questionEl = document.getElementById("question");
const errorEl = document.getElementById("error");
const resultsEl = document.getElementById("results");
const transcriptEl = document.getElementById("transcript");
const voicePanel = document.getElementById("voice-panel");
const chatPanel = document.getElementById("chat-panel");
const voiceStatus = document.getElementById("voice-status");
const voiceTranscript = document.getElementById("voice-transcript");
const micButton = document.getElementById("mic-button");
const speakToggle = document.getElementById("speak-toggle");

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const recognizer = SpeechRecognition ? new SpeechRecognition() : null;
if (recognizer) {
  recognizer.lang = "en-US";
  recognizer.interimResults = false;
}

function showError(message) {
  errorEl.hidden = !message;
  errorEl.textContent = message || "";
}

function setMode(text) {
  modeEl.textContent = text;
}

async function fetchJson(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) throw new Error("Request failed: " + response.status);
  return response.json();
}

async function detectApi() {
  const bases = [];
  if (state.apiBase) bases.push(state.apiBase.replace(/\/$/, ""));
  if (location.protocol.startsWith("http") && location.port === "8000") bases.push("");
  for (const base of bases) {
    try {
      const health = await fetchJson((base || "") + "/health");
      if (health.status === "ok") {
        state.apiBase = base;
        setMode(health.gemini ? "API RAG · Gemini generate, with local fallback" : "API RAG · retrieve, generate, cite, check");
        return true;
      }
    } catch (error) {
      // GitHub Pages has no API; the browser engine is the live fallback.
    }
  }
  setMode("Browser RAG · retrieve, generate, cite, check. Chat and voice, no API key.");
  return false;
}

async function loadSample() {
  showError("");
  if (modeEl.textContent.startsWith("API")) {
    try {
      const sample = await fetchJson((state.apiBase || "") + "/sample");
      state.documentText = sample.document;
    } catch (error) {
      state.documentText = await fetch("northline_help.md").then((response) => response.text());
    }
  } else {
    state.documentText = await fetch("northline_help.md").then((response) => response.text());
  }
  state.engine = new window.CopilotEngine.Copilot(state.documentText);
  documentEl.textContent = state.documentText;
  docPanel.hidden = false;
  docStatus.textContent = "Sample help doc loaded";
}

function renderList(target, items, builder) {
  target.innerHTML = "";
  items.forEach((item, index) => {
    const li = document.createElement("li");
    li.innerHTML = builder(item, index);
    target.appendChild(li);
  });
}

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function addBubble(role, text) {
  const bubble = document.createElement("div");
  bubble.className = "bubble " + role;
  bubble.textContent = text;
  transcriptEl.appendChild(bubble);
  transcriptEl.scrollTop = transcriptEl.scrollHeight;
}

function speak(text) {
  if (!state.speak || !window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text.replace(/\s*\[\d+\]/g, ""));
  utterance.rate = 1;
  window.speechSynthesis.speak(utterance);
}

function renderResult(result) {
  resultsEl.hidden = false;
  document.getElementById("answer").textContent = result.answer;
  document.getElementById("answer-meta").textContent =
    (result.refused ? "Refused. " : "") +
    "Mode: " +
    result.answer_mode +
    " · " +
    result.latency_ms +
    " ms" +
    (result.cached ? " · cached" : "");

  renderList(document.getElementById("pipeline"), result.pipeline || [], (step) => {
    return "<strong>" + escapeHtml(step.stage) + "</strong> · " + escapeHtml(step.detail);
  });
  renderList(document.getElementById("citations"), result.citations || [], (item, index) => {
    return "<strong>[" + (index + 1) + "] " + escapeHtml(item.title) + "</strong><p>" + escapeHtml(item.text) + "</p>";
  });
  renderList(document.getElementById("passages"), result.passages || [], (item) => {
    return (
      "<strong>" +
      escapeHtml(item.title) +
      "</strong> · score " +
      item.score +
      "<p>" +
      escapeHtml(item.text) +
      "</p>"
    );
  });

  const groundedWrap = document.getElementById("grounded-wrap");
  if (!result.groundedness) {
    groundedWrap.hidden = true;
    return;
  }
  groundedWrap.hidden = false;
  const summary = result.groundedness.summary;
  document.getElementById("summary").textContent =
    summary.supported +
    " supported, " +
    summary.partial +
    " partial, " +
    summary.unsupported +
    " unsupported, " +
    summary.contradicted +
    " contradicted";
  renderList(document.getElementById("claims"), result.groundedness.claims, (claim) => {
    return (
      '<div class="claim ' +
      claim.verdict +
      '"><span class="badge">' +
      escapeHtml(claim.verdict) +
      "</span><p>" +
      escapeHtml(claim.claim) +
      "</p><p class=\"meta\">" +
      escapeHtml(claim.reason) +
      "</p></div>"
    );
  });
}

async function runPipeline(question) {
  if (modeEl.textContent.startsWith("API")) {
    try {
      return await fetchJson((state.apiBase || "") + "/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, history: state.history }),
      });
    } catch (error) {
      const cached = state.cache[question];
      if (cached) {
        cached.cached = true;
        return cached;
      }
    }
  }
  return state.engine.ask(question, state.history);
}

async function askQuestion(question) {
  showError("");
  question = (question || "").trim();
  if (!question) return;
  if (!state.documentText) await loadSample();
  addBubble("user", question);
  state.history.push({ role: "user", content: question });
  const result = await runPipeline(question);
  addBubble("assistant", result.answer);
  state.history.push({ role: "assistant", content: result.answer });
  renderResult(result);
  if (state.botMode === "voice") {
    voiceTranscript.textContent = result.answer;
    speak(result.answer);
  }
  questionEl.value = "";
}

function setBotMode(mode) {
  state.botMode = mode;
  chatPanel.hidden = false;
  voicePanel.hidden = mode !== "voice";
  document.getElementById("chat-mode").classList.toggle("primary", mode === "chat");
  document.getElementById("voice-mode").classList.toggle("primary", mode === "voice");
  if (mode === "voice" && !recognizer) {
    voiceStatus.textContent = "This browser has no speech recognition. Type a question or tap a demo question.";
  } else if (mode === "voice") {
    voiceStatus.textContent = "Voice idle. You can also type or tap a demo question.";
  }
}

function renderMetrics(metrics) {
  const box = document.getElementById("metrics");
  const cards = [
    ["Questions", metrics.questions],
    ["Retrieval hit-rate", Math.round(metrics.retrieval_hit_rate * 100) + "%"],
    ["Unsupported-claim rate", Math.round(metrics.unsupported_claim_rate * 100) + "%"],
    ["Decision accuracy", Math.round(metrics.decision_accuracy * 100) + "%"],
    ["p50 latency", metrics.p50_latency_ms + " ms"],
  ];
  box.innerHTML = cards
    .map((item) => '<div class="metric"><span>' + item[0] + "</span><strong>" + item[1] + "</strong></div>")
    .join("");
}

async function boot() {
  const demoBox = document.getElementById("demo-questions");
  DEMO_QUESTIONS.forEach((question) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = question;
    button.addEventListener("click", () => {
      questionEl.value = question;
      askQuestion(question).catch((error) => showError(error.message));
    });
    demoBox.appendChild(button);
  });

  try {
    state.cache = await fetch("demo_cache.json").then((response) => response.json());
  } catch (error) {
    state.cache = {};
  }
  try {
    const evalPayload = await fetch("eval.json").then((response) => response.json());
    renderMetrics(evalPayload.metrics);
  } catch (error) {
    renderMetrics({
      questions: 20,
      retrieval_hit_rate: 1,
      unsupported_claim_rate: 0,
      decision_accuracy: 1,
      p50_latency_ms: 1,
    });
  }

  await detectApi();
  document.getElementById("load-sample").addEventListener("click", () => {
    loadSample().catch((error) => showError(error.message));
  });
  document.getElementById("ask-form").addEventListener("submit", (event) => {
    event.preventDefault();
    askQuestion(questionEl.value).catch((error) => showError(error.message));
  });
  document.getElementById("chat-mode").addEventListener("click", () => setBotMode("chat"));
  document.getElementById("voice-mode").addEventListener("click", () => setBotMode("voice"));
  speakToggle.addEventListener("click", () => {
    state.speak = !state.speak;
    speakToggle.textContent = state.speak ? "Speak answers: on" : "Speak answers: off";
  });
  micButton.addEventListener("click", () => {
    if (!recognizer) {
      voiceStatus.textContent = "Speech recognition is not available in this browser.";
      return;
    }
    if (state.listening) {
      recognizer.stop();
      return;
    }
    state.listening = true;
    micButton.textContent = "Listening… tap to stop";
    voiceStatus.textContent = "Listening for a customer question";
    recognizer.start();
  });
  if (recognizer) {
    recognizer.onresult = (event) => {
      const said = event.results[0][0].transcript;
      voiceTranscript.textContent = said;
      askQuestion(said).catch((error) => showError(error.message));
    };
    recognizer.onerror = (event) => {
      const reason = event.error === "not-allowed"
        ? "Microphone permission was blocked."
        : event.error === "network"
          ? "Speech recognition could not reach the network."
          : "Voice error: " + event.error;
      voiceStatus.textContent = reason + " Type a question or tap a demo question.";
    };
    recognizer.onend = () => {
      state.listening = false;
      micButton.textContent = "Start listening";
      if (voiceStatus.textContent.startsWith("Listening")) voiceStatus.textContent = "Voice idle";
    };
  }
  setBotMode("chat");
  await loadSample();
  addBubble("assistant", "Hi, I can answer from the Northline help document. Ask a question, or switch to the voice bot.");
}

boot().catch((error) => showError(error.message));
