# JARVIS Tamil — Local Voice Assistant v1

A starter local-first Tamil/Tanglish voice assistant using Python, Ollama, faster-whisper, and edge-tts.

## Features
- Tamil / English / Tanglish voice input
- Local LLM through Ollama
- Persistent instruction/skill memory
- Voice command to add a new instruction
- Safe code-change planning: the assistant does NOT execute arbitrary self-modifying code
- Text mode for testing without a microphone
- Tamil-capable cloud TTS fallback via edge-tts (requires internet)

## Requirements
- Python 3.11 recommended
- Ollama installed and running
- A multilingual model pulled in Ollama, e.g. `qwen3:8b` if your machine can run it
- Microphone and speakers for voice mode

## Install

### Windows
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

### Linux/macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Then:
```bash
ollama pull qwen3:8b
```

Run:
```bash
python main.py
```

Text-only mode:
```bash
python main.py --text
```

## Voice commands
Examples:
- "Jarvis, learn that I prefer concise answers."
- "Jarvis, remember that I use Python and Power BI."
- "Jarvis, forget that I prefer concise answers."
- "Jarvis, what did you learn about me?"

The `learn`/`remember` commands update `data/memory.json`.

## Architecture
Microphone -> Whisper STT -> Local Ollama -> Memory/Tools -> Edge TTS -> Speaker

## Safety
The v1 agent deliberately does not allow the LLM to rewrite and execute arbitrary Python files from a voice command. A future version can add a sandboxed code-generation pipeline with backups, tests, diff review, and explicit approval.

## FRIDAY Phase 1

Phase 1 adds a central tool-first agent architecture:

- `app/core/agent_router.py` — classifies requests into supported agent categories.
- `app/core/permissions.py` — manages pending approvals, allowlists, and execution history.
- `app/core/execution_system.py` — dispatches requests through modular agents.
- `app/core/hybrid_config.py` — safely exposes provider configuration status.
- `app/agents/` — modular Friday, Lucky, desktop, and placeholder agent implementations.

Browser and desktop actions are handled by Lucky or Friday. Desktop actions are pending until approved in the dashboard.

Optional environment settings:

```env
OLLAMA_HOST=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3:8b
SEARCH_PROVIDER=bing
SEARCH_API_KEY=
CLOUD_AI_BASE_URL=
CLOUD_AI_API_KEY=
CLOUD_IMAGE_API_KEY=
```

Do not put API credentials in frontend JavaScript or source files.

## FRIDAY Phase 2 – Internet Research

Phase 2 adds a public Internet Research Agent with configurable search providers:

- Bing RSS by default
- Tavily when `TAVILY_API_KEY` is configured
- SearXNG when `SEARXNG_URL` is configured

The research browser uses Playwright Chromium to extract public pages, with URL validation blocking localhost and private/reserved network addresses. Downloads and external submissions are not executed automatically.

Reports are generated only when requested and saved in `data/reports/`:

- Markdown
- TXT
- DOCX
- PDF

Example dashboard/API commands:

- `Search the latest AI developments.`
- `Research electric vehicle technology in India.`
- `Compare the latest automotive industry trends.`
- `Prepare a detailed report about AI in automotive manufacturing.`

Optional environment settings:

```env
SEARCH_PROVIDER=bing
TAVILY_API_KEY=
SEARXNG_URL=
```

Install Phase 2 browser support:

```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
```

## FRIDAY Phase 3 – Document Intelligence

Phase 3 extends the existing application (it does not replace Phase 1/2) with local document extraction, question answering, comparison, and a persistent searchable index.

Supported inputs: PDF, scanned PDF (OCR when Tesseract is installed), DOCX, XLSX, CSV, and TXT. Extracted sections retain PDF page numbers and spreadsheet sheet labels; DOCX layout pagination is not reliably available and is cited as a document section. Extraction reports unreadable pages and OCR failures where detected.

The dashboard's **Documents** section supports upload, extraction preview, selecting two documents for comparison, local indexing, and document Q&A with quoted source text and citations. Chat and voice requests can use the document agent, for example:

- “FRIDAY, analyse this property document.”
- “Find the registration date.”
- “Compare these two PDFs.” (select exactly two library documents)
- “Explain the encumbrance certificate.”
- “Search my document library for this property.”
- “Find missing details in this document.”

Documents are stored under `data/documents/`; ChromaDB data and its catalog persist under that folder across restarts. Indexing, replacement, and deletion require confirmation in the dashboard. The document assistant retrieves indexed excerpts when answering; the model has **not permanently learned** or been trained on the files. Document content is sent only to a loopback Ollama service by default. If `OLLAMA_HOST` points elsewhere, document indexing/analysis is blocked unless the user explicitly sets `DOCUMENT_ALLOW_REMOTE_MODEL=true` in `.env`; enabling it authorizes sending private document content to that configured host.

### Local models and OCR

Install dependencies and obtain the embedding model in Ollama:

```powershell
python -m pip install -r requirements.txt
ollama pull qwen3:8b
ollama pull nomic-embed-text
```

`OLLAMA_EMBED_MODEL` selects the local embedding model, and `DOCUMENT_MAX_BYTES` configures the maximum individual upload size (default 25 MiB). For scanned PDFs, install the Tesseract OCR executable separately and ensure it is available on `PATH`; on Windows, `TESSERACT_CMD` may point to its executable. If unavailable, the reader reports the page OCR error rather than claiming extraction succeeded. OCR quality depends on scan clarity and installed language packs.

### TNREGINET research

FRIDAY can search publicly available official-domain TNREGINET information and explain general registration terminology, procedures, guideline value concepts, and encumbrance-certificate information. Results include official URLs and access dates when available. CAPTCHA, login, and website access controls are not bypassed. FRIDAY does not submit applications/transactions and cannot verify legal ownership or title from uploaded documents. This is general information, not legal advice; consult the official portal at https://tnreginet.gov.in/ and a qualified professional for case-specific decisions.

### Phase 3 limits

- The embedding/index operation needs the configured local Ollama embedding model; it does not silently send documents to a cloud embedding API.
- PDF page numbers are retained; DOCX pagination is renderer-dependent and not asserted. XLSX uses sheet labels rather than printed-page numbers.
- OCR is optional system software, not installed by the Python package. OCR errors and empty pages are returned in extraction metadata.
- Property-document comparison is informational and does not establish title, ownership, authenticity, or legal sufficiency.

## Local capability checks and agent traces

The Flask agent dispatcher now applies a default-deny agent/tool pairing policy. Only known read-only paths are dispatched; desktop/browser opening operations are marked approval-required and continue through FRIDAY's pending-approval flow. The router also rejects mismatched agent/tool classifications. Document indexing, replacement, and deletion remain on separate endpoints that require explicit confirmation.

Dispatcher trace metadata is stored locally in `data/traces/agent_traces.sqlite3` and can be queried from `/api/traces/recent`. Traces include agent/tool identifiers, outcome, required capabilities, duration, input length, and error type. They deliberately do not store prompts, document excerpts, URLs, paths, or tool arguments. The Dashboard's Agent Activity panel shows recent run outcomes. The store is append-only through the application; a retention/rotation control is not included yet.

This is an allowlist and audit foundation, not a complete OS security boundary. It applies to requests routed through the Flask agent dispatcher; legacy direct assistant actions remain individually constrained by their existing fixed command patterns and allowlists. Do not expose FRIDAY's loopback server externally without authentication and additional hardening.

## FRIDAY Command Centre

The dashboard now provides a desktop-first HUD for Command Centre, Web Research, Document Intelligence, Property Intelligence, Desktop Control, AI Image Studio, Code Intelligence, Memory, and Settings. The central reactor and agent monitor reflect real task and SSE events rather than synthetic completion values.

Backend additions:

- `app/core/events.py` — structured Server-Sent Events for task lifecycle updates.
- `app/core/task_store.py` — persistent SQLite task status, cancellation, history, and restart recovery.
- `app/core/system_monitor.py` — real CPU, RAM, disk, GPU, platform, and connectivity metrics where supported.
- `app/core/desktop_tools.py` — allowlisted application, approved-folder, file, search, and screenshot operations.
- `/api/events` — live event stream.
- `/api/tasks` and `/api/tasks/<task_id>/cancel` — task history and cancellation.
- `/api/system` — real system telemetry.
- `/api/desktop/request` — approval-protected desktop operations.
- `/api/voice/listen` — explicit-consent, bounded microphone transcription only; it does not continuously record.

Desktop operations require backend allowlists and the existing approval centre. Unregistered applications, arbitrary shell commands, unapproved folders, source modification, scripts, packages, and external sending remain blocked. Restart recovery marks interrupted tasks and never automatically resumes or repeats them.

Install the added monitoring and desktop dependencies:

```powershell
python -m pip install -r requirements.txt
```

Remaining implementation boundaries:

- Image generation and coding assistant require future dedicated, approved providers/tools.
- Project execution is intentionally not enabled.
- SSE is process-local and is best suited to the existing loopback Flask deployment.
- GPU metrics are available only when NVIDIA `nvidia-smi` is present.
- Screenshot support is optional and requires an approved screenshot directory.
