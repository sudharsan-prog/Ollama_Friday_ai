const messages = document.querySelector("#messages");
const chatForm = document.querySelector("#chat-form");
const chatInput = document.querySelector("#chat-input");
const speakToggle = document.querySelector("#speak-toggle");
const voiceLabel = document.querySelector("#voice-label");
const languageSelect = document.querySelector("#language-select");
let activeDocumentId = null;

document.querySelectorAll(".nav-button[data-section]").forEach(button => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".nav-button").forEach(item => item.classList.toggle("active", item === button));
    document.querySelectorAll(".content-section").forEach(section => section.classList.toggle("active", section.id === `${button.dataset.section}-section`));
    document.querySelector("#section-title").textContent = button.dataset.section === "documents" ? "Document Intelligence" : "Chat with FRIDAY";
    if (button.dataset.section === "documents") refreshDocuments();
  });
});

function appendMessage(role, text) {
  const article = document.createElement("article");
  article.className = `message ${role}`;

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = role === "user" ? "Y" : "F";

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.textContent = text;

  article.append(avatar, bubble);
  messages.append(article);
  messages.scrollTop = messages.scrollHeight;
  return article;
}

async function sendMessage(text) {
  const clean = text.trim();
  if (!clean) return;

  appendMessage("user", clean);
  chatInput.value = "";

  const thinking = appendMessage("assistant thinking", "Thinking...");
  let liveBubble = null;
  let fullText = "";

  try {
    const response = await fetch("/api/agent/execute", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: clean,
        language: languageSelect.value,
        screenshot: false,
        formats: (() => {
          const format = document.querySelector("#report-format")?.value;
          return format && format !== "none" ? [format] : [];
        })(),
        document_ids: selectedDocumentIds(),
      }),
    });

    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Agent execution failed");

    thinking.remove();

    const classification = data.classification;
    if (classification && classification.agent) {
      document.querySelector("#selected-agent").textContent = `Selected: ${classification.agent}`;
    }

    let fullText = data.needs_clarification
      ? (data.message || "Please clarify your request.")
      : (data.response || data.error || "Agent returned no response.");
    const spokenText = fullText;
    const sourceRecords = data.data?.sources || [];
    if (classification?.agent === "document_analysis" && sourceRecords.length) {
      fullText += "\n\nVerified document sources:\n" + sourceRecords.map(source =>
        `${source.filename} · ${source.page_number ? `Page ${source.page_number}` : source.page_label}\nExtracted text: ${source.text}`
      ).join("\n\n");
    }

    appendMessage("assistant", fullText);
    if (data.requires_approval || data.data?.requires_approval) {
      appendMessage("assistant", "Please approve or reject this action in the Agent Activity panel.");
    }
    refreshPendingActions();
    if (spokenText) speakResponse(spokenText);
  } catch (error) {
    thinking.remove();
    appendMessage("assistant", `மன்னிக்கவும்: ${error.message}`);
  }
}

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;

if (SpeechRecognition) {
  recognition = new SpeechRecognition();
  recognition.lang = "ta-IN";
  recognition.interimResults = false;
  recognition.continuous = false;

  recognition.onstart = () => {
    speakToggle.classList.add("listening");
    voiceLabel.textContent = "Listening";
  };

  recognition.onresult = event => {
    const transcript = event.results[0][0].transcript;
    chatInput.value = transcript;
    sendMessage(transcript);
  };

  recognition.onend = () => {
    speakToggle.classList.remove("listening");
    voiceLabel.textContent = "Speak";
  };

  recognition.onerror = event => {
    speakToggle.classList.remove("listening");
    voiceLabel.textContent = "Speak";
    appendMessage("assistant", `Voice recognition error: ${event.error}`);
  };
}

speakToggle.addEventListener("click", () => {
  if (!recognition) {
    appendMessage("assistant", "இந்த browserல் voice recognition இல்லை. Chrome browser பயன்படுத்துங்கள்.");
    return;
  }
  recognition.lang = languageSelect.value === "en-IN" ? "en-IN" : "ta-IN";
  recognition.start();
});

let currentSpeechAudio = null;

async function speakResponse(text) {
  if (!text) return;

  try {
    if (currentSpeechAudio) {
      currentSpeechAudio.pause();
      currentSpeechAudio.currentTime = 0;
    }

    const response = await fetch("/api/speak", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, language: languageSelect.value }),
    });

    if (!response.ok) throw new Error("Server Tamil TTS unavailable");

    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    currentSpeechAudio = new Audio(url);
    currentSpeechAudio.addEventListener("ended", () => URL.revokeObjectURL(url), { once: true });
    await currentSpeechAudio.play();
  } catch (error) {
    console.warn(error);

    // Browser fallback for English or when offline Tamil audio is unavailable.
    if (!("speechSynthesis" in window)) return;
    speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = languageSelect.value === "en-IN" ? "en-IN" : "ta-IN";
    utterance.rate = 0.92;
    const voices = speechSynthesis.getVoices();
    const preferredLang = utterance.lang.toLowerCase().startsWith("ta") ? "ta" : "en";
    const femaleVoiceNames = ["pallavi", "neerja", "female", "zira", "hazel", "susan"];
    const voice = voices.find(candidate => {
      const details = `${candidate.name} ${candidate.lang}`.toLowerCase();
      return details.startsWith(preferredLang) && femaleVoiceNames.some(name => details.includes(name));
    }) || voices.find(candidate => candidate.lang.toLowerCase().startsWith(preferredLang));
    if (voice) utterance.voice = voice;
    speechSynthesis.speak(utterance);
  }
}

fetch("/api/status")
  .then(response => response.json())
  .then(data => {
    document.querySelector("#model-name").textContent = data.model;
    updateKnowledgeStatus(data.documents);
  })
  .catch(() => {});

chatForm.addEventListener("submit", event => {
  event.preventDefault();
  sendMessage(chatInput.value);
});

async function refreshPendingActions() {
  try {
    const response = await fetch("/api/permissions/pending");
    const data = await response.json();

    const pending = document.querySelector("#pending-actions");
    pending.innerHTML = "";
    if (!data.pending || data.pending.length === 0) {
      pending.innerHTML = '<span class="muted">No pending actions</span>';
    } else {
      for (const item of data.pending) {
        const row = document.createElement("div");
        row.className = "approval-item";

        const label = document.createElement("div");
        label.textContent = `${item.action}: ${JSON.stringify(item.payload)}`;

        const approve = document.createElement("button");
        approve.type = "button";
        approve.textContent = "Approve";
        approve.addEventListener("click", () => resolvePending(item.id, "approve"));

        const reject = document.createElement("button");
        reject.type = "button";
        reject.textContent = "Reject";
        reject.addEventListener("click", () => resolvePending(item.id, "reject"));

        row.append(label, approve, reject);
        pending.append(row);
      }
    }

    const history = document.querySelector("#activity-history");
    history.innerHTML = "";
    for (const item of (data.history || []).slice(0, 8)) {
      const row = document.createElement("div");
      row.className = "history-item";
      row.textContent = `${item.status}: ${item.action}`;
      history.append(row);
    }
  } catch (error) {
    console.warn(error);
  }
}

async function resolvePending(actionId, operation) {
  try {
    const response = await fetch(`/api/permissions/${actionId}/${operation}`, { method: "POST" });
    const data = await response.json();
    appendMessage("assistant", data.success ? `Action ${operation}d successfully.` : (data.error || `Could not ${operation} the action.`));
    refreshPendingActions();
  } catch (error) {
    appendMessage("assistant", `Could not update the pending action: ${error.message}`);
  }
}

async function refreshResearchStatus() {
  try {
    const response = await fetch("/api/research/status");
    const data = await response.json();
    const container = document.querySelector("#research-status");
    if (!container) return;


async function refreshAgentTraces() {
  const container = document.querySelector("#agent-trace-status");
  if (!container) return;
  try {
    const response = await fetch("/api/traces/recent?limit=5");
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Trace history unavailable");
    container.replaceChildren();
    const title = document.createElement("div");
    title.className = "agent-panel-title";
    title.textContent = `Recent agent runs · ${data.traces.length}`;
    container.append(title);
    for (const trace of data.traces) {
      const row = document.createElement("div");
      row.className = "history-item";
      row.textContent = `${trace.outcome}: ${trace.agent}/${trace.tool} · ${trace.duration_ms} ms`;
      container.append(row);
    }
    if (!data.traces.length) {
      const empty = document.createElement("span");
      empty.className = "muted";
      empty.textContent = "No agent runs recorded";
      container.append(empty);
    }
  } catch (error) {
    container.textContent = error.message;
  }
}
    const active = data.active;
    if (!active) {
refreshAgentTraces();
setInterval(refreshAgentTraces, 5000);
      container.innerHTML = '<span class="muted">No research active</span>';
      return;
    }

    container.innerHTML = "";
    for (const line of [
      `Status: ${active.status}`,
      `Sources: ${active.sources_collected || 0}`,
      `Sites: ${(active.websites_visited || []).length}`,
      `Analysis: ${active.analysis_progress || "not_started"}`,
      `Report: ${active.report_status || "not_requested"}`,
    ]) {
      const row = document.createElement("div");
      row.className = "research-line";
      row.textContent = line;
      container.append(row);
    }

    for (const filePath of active.report_files || []) {
      const link = document.createElement("a");
      link.href = `/api/research/report?path=${encodeURIComponent(filePath)}`;
      link.textContent = `Download ${filePath.split(/[\\/]/).pop()}`;
      link.className = "report-link";
      container.append(link);
    }
  } catch (error) {
    console.warn(error);
  }
}

refreshPendingActions();
refreshResearchStatus();
setInterval(refreshPendingActions, 5000);
setInterval(refreshResearchStatus, 3000);

function selectedDocumentIds() {
  const checked = [...document.querySelectorAll(".document-select:checked")].map(input => input.value);
  return checked.length ? checked : (activeDocumentId ? [activeDocumentId] : []);
}

function updateKnowledgeStatus(status) {
  const message = status ? `Index: ${status.indexed_documents || 0} documents · ${status.chunks || 0} chunks` : "Local knowledge base status unavailable";
  const target = document.querySelector("#knowledge-status");
  const sidebar = document.querySelector("#document-status");
  if (target) target.textContent = message;
  if (sidebar) sidebar.textContent = message;
}

async function refreshDocuments() {
  try {
    const response = await fetch("/api/documents");
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not load document library");
    updateKnowledgeStatus(data.knowledge_base);
    const library = document.querySelector("#document-library");
    library.replaceChildren();
    if (!data.documents.length) {
      library.textContent = "No documents uploaded yet.";
      library.className = "document-list muted";
      return;
    }
    library.className = "document-list";
    for (const item of data.documents) {
      const row = document.createElement("div");
      row.className = "document-row";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.className = "document-select";
      checkbox.value = item.id;
      checkbox.setAttribute("aria-label", `Select ${item.filename} for comparison`);
      const details = document.createElement("div");
      const name = document.createElement("strong");
      name.textContent = item.filename;
      const meta = document.createElement("small");
      meta.textContent = `${item.file_type.toUpperCase()} · ${item.page_count} sections · ${item.indexed ? `Indexed (${item.chunks || 0} chunks)` : "Not indexed"}`;
      const actions = document.createElement("div");
      actions.className = "document-actions";
      const preview = document.createElement("button");
      preview.type = "button";
      preview.textContent = "Preview";
      preview.addEventListener("click", () => loadDocumentPreview(item.id));
      actions.append(preview);
      if (!item.indexed) {
        const index = document.createElement("button");
        index.type = "button";
        index.textContent = "Index locally";
        index.addEventListener("click", () => indexDocument(item.id, item.filename));
        actions.append(index);
      } else {
        const replace = document.createElement("button");
        replace.type = "button";
        replace.textContent = "Replace file";
        replace.addEventListener("click", () => chooseReplacement(item.id, item.filename));
        actions.append(replace);
      }
      const remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = "Delete";
      remove.className = "danger";
      remove.addEventListener("click", () => deleteDocument(item.id, item.filename));
      actions.append(remove);
      details.append(name, meta, actions);
      row.append(checkbox, details);
      library.append(row);
    }
  } catch (error) {
    document.querySelector("#document-library").textContent = error.message;
  }
}

async function loadDocumentPreview(id) {
  const state = document.querySelector("#processing-status");
  state.textContent = "Extracting locally…";
  try {
    const response = await fetch(`/api/documents/${encodeURIComponent(id)}/preview`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Preview failed");
    const doc = data.document;
    activeDocumentId = id;
    document.querySelector("#preview-title").textContent = doc.filename;
    document.querySelector("#document-preview").textContent = doc.pages.map(page => `--- ${page.page_label || `Page ${page.page_number}`} ---\n${page.text || "[No readable text]"}`).join("\n\n");
    document.querySelector("#document-errors").textContent = (doc.errors || []).map(error => `${error.page ? `Page ${error.page}: ` : ""}${error.error}`).join("\n");
    state.textContent = `Processed · ${doc.page_count} sections`;
  } catch (error) {
    state.textContent = error.message;
  }
}

document.querySelector("#document-upload-form")?.addEventListener("submit", async event => {
  event.preventDefault();
  const fileInput = document.querySelector("#document-file");
  if (!fileInput.files[0]) return;
  const state = document.querySelector("#processing-status");
  state.textContent = "Uploading and extracting on this device…";
  const form = new FormData();
  form.append("file", fileInput.files[0]);
  try {
    const response = await fetch("/api/documents/upload", { method: "POST", body: form });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Upload failed");
    state.textContent = data.message;
    fileInput.value = "";
    await refreshDocuments();
    await loadDocumentPreview(data.document.id);
  } catch (error) {
    state.textContent = error.message;
  }
});

async function indexDocument(id, filename) {
  if (!window.confirm(`Index “${filename}” locally so it can be searched and used for Q&A?`)) return;
  document.querySelector("#processing-status").textContent = "Generating local embeddings…";
  try {
    const response = await fetch(`/api/documents/${encodeURIComponent(id)}/index`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ confirmed: true }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Indexing failed");
    document.querySelector("#processing-status").textContent = `Indexed locally: ${data.chunks} chunks.`;
    updateKnowledgeStatus(data.knowledge_base);
    await refreshDocuments();
  } catch (error) {
    document.querySelector("#processing-status").textContent = error.message;
  }
}

async function deleteDocument(id, filename) {
  if (!window.confirm(`Permanently delete “${filename}” and its local index? This cannot be undone.`)) return;
  try {
    const response = await fetch(`/api/documents/${encodeURIComponent(id)}`, {
      method: "DELETE", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ confirmed: true }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Delete failed");
    if (activeDocumentId === id) activeDocumentId = null;
    document.querySelector("#processing-status").textContent = `Deleted ${filename}.`;
    await refreshDocuments();
  } catch (error) {
    document.querySelector("#processing-status").textContent = error.message;
  }
}

function chooseReplacement(id, filename) {
  const chooser = document.createElement("input");
  chooser.type = "file";
  chooser.accept = ".pdf,.docx,.xlsx,.csv,.txt";
  chooser.addEventListener("change", async () => {
    const file = chooser.files[0];
    if (!file || !window.confirm(`Replace “${filename}” with “${file.name}”? Its old searchable index will be removed.`)) return;
    const form = new FormData();
    form.append("file", file);
    form.append("confirmed", "true");
    document.querySelector("#processing-status").textContent = "Replacing document locally…";
    try {
      const response = await fetch(`/api/documents/${encodeURIComponent(id)}`, { method: "PUT", body: form });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Replacement failed");
      document.querySelector("#processing-status").textContent = data.message;
      await refreshDocuments();
      await loadDocumentPreview(id);
    } catch (error) {
      document.querySelector("#processing-status").textContent = error.message;
    }
  }, { once: true });
  chooser.click();
}

document.querySelector("#document-question-form")?.addEventListener("submit", async event => {
  event.preventDefault();
  const question = document.querySelector("#document-question").value.trim();
  if (!question) return;
  const answerBox = document.querySelector("#document-answer");
  answerBox.textContent = "Searching local document index and asking FRIDAY…";
  try {
    const response = await fetch("/api/documents/ask", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, document_ids: selectedDocumentIds(), language: languageSelect.value }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Question failed");
    answerBox.replaceChildren();
    const answer = document.createElement("div");
    answer.textContent = `AI answer: ${data.answer}\n\nAI interpretation: ${data.interpretation || "None provided."}`;
    answerBox.append(answer);
    for (const source of data.sources || []) {
      const citation = document.createElement("div");
      citation.className = "citation-card";
      citation.textContent = `Source: ${source.filename} · ${source.page_number ? `Page ${source.page_number}` : source.page_label}\nExtracted text:\n${source.text}`;
      answerBox.append(citation);
    }
  } catch (error) {
    answerBox.textContent = error.message;
  }
});

document.querySelector("#compare-documents")?.addEventListener("click", async () => {
  const ids = [...document.querySelectorAll(".document-select:checked")].map(input => input.value);
  if (ids.length !== 2) {
    document.querySelector("#processing-status").textContent = "Select exactly two documents using the checkboxes.";
    return;
  }
  const box = document.querySelector("#document-answer");
  box.textContent = "Comparing extracted text locally…";
  try {
    const response = await fetch("/api/documents/compare", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ document_ids: ids }) });
    const data = await response.json();
    if (!response.ok || !data.success) throw new Error(data.error || "Comparison failed");
    box.replaceChildren();
    const comparison = document.createElement("div");
    comparison.textContent = `Document comparison (AI interpretation):\n${data.response}`;
    box.append(comparison);
    for (const source of data.data?.sources || []) {
      const citation = document.createElement("div");
      citation.className = "citation-card";
      citation.textContent = `Source: ${source.filename} · ${source.page_number ? `Page ${source.page_number}` : source.page_label}\nExtracted text:\n${source.text}`;
      box.append(citation);
    }
  } catch (error) {
    box.textContent = error.message;
  }
});

refreshDocuments();
