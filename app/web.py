import os
import threading
from io import BytesIO
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import Flask, Response, jsonify, render_template, request, send_file, stream_with_context
from dotenv import load_dotenv

from app.agent import JarvisAgent
from app.memory import MemoryStore
from app.core.permissions import PermissionManager
from app.core.agent_router import AgentRouter as Phase1Router
from app.core.execution_system import AgentExecutionSystem
from app.core.capabilities import CapabilityPolicy
from app.core.trace_store import AgentTraceStore
from app.core.hybrid_config import HybridAIConfig
from app.research.search_provider import SearchProvider
from app.research.browser import ResearchBrowser
from app.research.analyzer import ResearchAnalyzer
from app.research.reporter import ReportGenerator
from app.research.agent import InternetResearchAgent
from app.documents import DocumentReader, DocumentKnowledgeBase, DocumentLibrary, DocumentAnalyzer, DocumentAnalysisAgent
from app.agents.tnreginet_agent import TNREGINETAgent
from app.core.events import UnifiedEventManager
from app.core.task_store import TaskStore
from app.core.system_monitor import SystemMonitor
from app.core.desktop_tools import DesktopAutomation


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(BASE_DIR, "data", "logs")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "friday.log")
logging.basicConfig(level=logging.INFO)
app_logger = logging.getLogger("friday")
app_logger.setLevel(logging.INFO)
if not any(getattr(handler, "baseFilename", None) == LOG_FILE for handler in app_logger.handlers):
    log_handler = RotatingFileHandler(LOG_FILE, maxBytes=2 * 1024 * 1024, backupCount=5, encoding="utf-8")
    log_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    app_logger.addHandler(log_handler)
app_logger.info("FRIDAY web application started")

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)

load_dotenv(os.path.join(BASE_DIR, ".env"))

DOCUMENT_ROOT = os.path.join(BASE_DIR, "data", "documents")
DOCUMENT_MAX_BYTES = int(os.getenv("DOCUMENT_MAX_BYTES", str(25 * 1024 * 1024)))
app.config["MAX_CONTENT_LENGTH"] = DOCUMENT_MAX_BYTES + 1024 * 1024

memory = MemoryStore(os.path.join(BASE_DIR, "data", "memory.json"))
agent = JarvisAgent(memory)
agent_lock = threading.Lock()

permissions = PermissionManager()
phase1_router = Phase1Router(model=agent.model, host=agent.host)
search_provider = SearchProvider()
research_browser = ResearchBrowser()
research_analyzer = ResearchAnalyzer(model=agent.model, host=agent.host)
report_generator = ReportGenerator()
internet_research_agent = InternetResearchAgent(
    search_provider=search_provider,
    browser=research_browser,
    analyzer=research_analyzer,
    reporter=report_generator,
    model=agent.model,
    host=agent.host,
)
document_reader = DocumentReader(os.path.join(DOCUMENT_ROOT, "files"), max_bytes=DOCUMENT_MAX_BYTES)
document_knowledge_base = DocumentKnowledgeBase(
    os.path.join(DOCUMENT_ROOT, "index"),
    model=os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text"),
    host=agent.host,
    allow_remote=os.getenv("DOCUMENT_ALLOW_REMOTE_MODEL", "false").strip().lower() in {"1", "true", "yes"},
)
document_library = DocumentLibrary(DOCUMENT_ROOT, document_reader, document_knowledge_base)
document_analyzer = DocumentAnalyzer(agent.model, agent.host, document_knowledge_base)
document_agent = DocumentAnalysisAgent(document_library, document_analyzer, agent.model, agent.host)
tnreginet_agent = TNREGINETAgent(search_provider, research_browser, research_analyzer)
capability_policy = CapabilityPolicy()
agent_trace_store = AgentTraceStore(os.path.join(BASE_DIR, "data", "traces", "agent_traces.sqlite3"))
execution_system = AgentExecutionSystem(
    agent, agent.lucky, permissions, internet_research_agent,
    document_agent=document_agent, tnreginet_agent=tnreginet_agent,
    capability_policy=capability_policy, trace_store=agent_trace_store,
)
hybrid_config = HybridAIConfig()
event_manager = UnifiedEventManager()
task_store = TaskStore(os.path.join(BASE_DIR, "data", "tasks", "friday_tasks.sqlite3"))
system_monitor = SystemMonitor()
desktop_automation = DesktopAutomation([os.getcwd(), os.path.expandvars(r"%USERPROFILE%\Documents"), os.path.expandvars(r"%USERPROFILE%\Downloads"), os.path.expandvars(r"%USERPROFILE%\Desktop")])

# Setup logging
log_dir = os.path.join(BASE_DIR, "logs")
os.makedirs(log_dir, exist_ok=True)
file_handler = RotatingFileHandler(os.path.join(log_dir, "app.log"), maxBytes=10 * 1024 * 1024, backupCount=5)
file_handler.setLevel(logging.INFO)
formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
file_handler.setFormatter(formatter)

console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(formatter)

logging.basicConfig(level=logging.INFO, handlers=[file_handler, console_handler])
logger = logging.getLogger(__name__)


@app.get("/")
def index():
    return render_template("command_centre.html")


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify({"error": "Upload exceeds the configured request-size limit."}), 413


@app.get("/api/status")
def status():
    return jsonify({
        "name": agent.name,
        "model": agent.model,
        "languages": ["Tamil", "English", "Tanglish"],
        "agent": agent.router.description(),
        "online": True,
        "sub_agents": [{"name": "Lucky", "role": "Browser search and answer agent"}],
        "pending_actions": permissions.list_pending(),
        "history": permissions.history(20),
        "hybrid": hybrid_config.to_safe_status(),
        "research": internet_research_agent.get_status(),
        "documents": document_knowledge_base.status(),
        "agent_trace_count": agent_trace_store.count(),
        "system": system_monitor.get(),
        "tasks": task_store.list(20),
        "event_history": event_manager.history(20),
    })


@app.post("/api/chat")
def chat():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()
    language = str(data.get("language", "auto")).strip()
    if not message:
        return jsonify({"error": "Message is required."}), 400

    try:
        with agent_lock:
            response = agent.handle(message, language=language)
        return jsonify({"response": response})
    except Exception as error:
        logger.error("Chat error: %s", str(error))
        return jsonify({"error": str(error)}), 500


@app.post("/api/search")
def search():
    data = request.get_json(silent=True) or {}
    query = str(data.get("query", "")).strip()
    if not query:
        return jsonify({"error": "Search query is required."}), 400

    try:
        results = agent.tools.browser_search(query)
        return jsonify({"query": query, "results": results})
    except Exception as error:
        logger.error("Search error: %s", str(error))
        return jsonify({"error": str(error)}), 500


@app.post("/api/chat/stream")
def chat_stream():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()
    language = str(data.get("language", "auto")).strip()
    if not message:
        return jsonify({"error": "Message is required."}), 400

    from queue import Queue

    chunks = Queue()

    def produce():
        streamed = [False]

        def on_chunk(piece):
            streamed[0] = True
            chunks.put(piece)

        try:
            with agent_lock:
                response = agent.handle(message, on_chunk=on_chunk, language=language)
            if not streamed[0] and response:
                chunks.put(response)
        except Exception as error:
            chunks.put("ERROR: " + str(error))
        finally:
            chunks.put(None)

    threading.Thread(target=produce, daemon=True).start()

    def events():
        while True:
            piece = chunks.get()
            if piece is None:
                break
            yield "data: " + piece.replace("\n", "\\n") + "\n\n"

    return Response(stream_with_context(events()), mimetype="text/event-stream")


@app.post("/api/speak")
def speak():
    data = request.get_json(silent=True) or {}
    text = str(data.get("text", "")).strip()
    language = str(data.get("language", "auto")).strip()
    if not text:
        return jsonify({"error": "Text is required."}), 400

    try:
        from app.tts import synthesize_speech_bytes

        audio_bytes = synthesize_speech_bytes(text, language=language)
        if not audio_bytes:
            return jsonify({"error": "Tamil speech synthesis is unavailable."}), 503

        mimetype = "audio/wav" if audio_bytes.startswith(b"RIFF") else "audio/mpeg"
        return send_file(
            BytesIO(audio_bytes),
            mimetype=mimetype,
            download_name="jarvis-speech" + (".wav" if mimetype == "audio/wav" else ".mp3"),
            as_attachment=False,
        )
    except Exception as error:
        app_logger.exception("Speech synthesis failed")
        return jsonify({"error": str(error)}), 500




def _run_single_intent(msg_text: str, language: str, data: dict):
    c = phase1_router.classify(msg_text, language)
    if c.get("needs_clarification"):
        return c
    aname = c["agent"]
    pl = dict(c["payload"])
    pl["message"] = msg_text
    pl["language"] = language
    pl["screenshot"] = bool(data.get("screenshot", False))
    pl["max_pages"] = max(1, min(int(data.get("max_pages", 5) or 5), 8))
    fmts = data.get("formats", [])
    if isinstance(fmts, str):
        fmts = [fmts]
    pl["formats"] = fmts
    if aname == "conversation":
        pl["tool"] = "answer"
    elif aname == "web_research":
        pl["tool"] = "search_web"
    elif aname in {"browser_control", "desktop_control"}:
        pl["tool"] = c["tool"]
    elif aname in {"document_analysis", "tnreginet"}:
        pl["tool"] = c["tool"]
        pl["operation"] = pl.get("operation") or ("research" if aname == "tnreginet" else "answer")
    res = execution_system.execute(aname, pl)
    res["classification"] = c
    txt = str(res.get("output") or res.get("data", {}).get("reply") or res.get("response") or res.get("message") or "").strip()
    if txt:
        res["response"] = txt
        res["spoken"] = str(res.get("data", {}).get("spoken") or txt).strip()
    return res


@app.post("/api/agent/execute")
def agent_execute():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()
    language = str(data.get("language", "auto")).strip()
    if not message:
        app_logger.warning("Agent execute rejected: empty message")
        return jsonify({"success": False, "error": "Message is required."}), 400

    app_logger.info("Agent execute started: %r (language=%s)", message, language)

    classification = phase1_router.classify(message, language)
    task_id = task_store.create(classification.get("agent") or "unknown", str(classification.get("tool") or "answer") if classification.get("success") else "clarify", message)
    event_manager.publish("task_started", "queued", "Task accepted.", task_id=task_id, agent_id=classification.get("agent") or "unknown", progress=5)

    if classification.get("needs_clarification"):
        task_store.update(task_id, status="waiting_approval", progress=20, message="Clarification required.")
        event_manager.publish("approval_required", "waiting_approval", "More information is required.", task_id=task_id, agent_id=classification.get("agent") or "router", progress=20)
        classification["task_id"] = task_id
        return jsonify(classification), 200

    agent_name = classification["agent"]
    payload = dict(classification["payload"])
    payload["message"] = message
    payload["language"] = language
    payload["screenshot"] = bool(data.get("screenshot", False))
    payload["max_pages"] = max(1, min(int(data.get("max_pages", 5) or 5), 8))

    formats = data.get("formats", [])
    if isinstance(formats, str):
        formats = [formats]
    payload["formats"] = formats

    if agent_name == "conversation":
        payload["tool"] = "answer"
    elif agent_name == "web_research":
        payload["tool"] = "search_web"
    elif agent_name == "browser_control":
        payload["tool"] = classification["tool"]
    elif agent_name == "desktop_control":
        payload["tool"] = classification["tool"]
    elif agent_name in {"document_analysis", "tnreginet"}:
        payload["tool"] = classification["tool"]
        payload["operation"] = payload.get("operation") or ("research" if agent_name == "tnreginet" else "answer")
        if data.get("document_ids"):
            payload["document_ids"] = data.get("document_ids")
        if data.get("document_id"):
            payload["document_id"] = data.get("document_id")

    task_store.update(task_id, status="running", progress=35, message="Agent selected and task running.")
    event_manager.publish("agent_selected", "running", f"Agent {agent_name} selected.", task_id=task_id, agent_id=agent_name, progress=35)
    event_manager.publish("progress_updated", "running", "Execution in progress.", task_id=task_id, agent_id=agent_name, progress=65)

    result = execution_system.execute(agent_name, payload)
    out_txt = str(result.get("output") or result.get("data", {}).get("reply") or result.get("response") or result.get("message") or "").strip()
    if out_txt:
        result["response"] = out_txt
        result["spoken"] = str(result.get("data", {}).get("spoken") or out_txt).strip()
    result["classification"] = classification
    result["task_id"] = task_id

    approval_required = bool(result.get("requires_approval") or result.get("data", {}).get("requires_approval") or result.get("data", {}).get("pending_action_id"))
    if approval_required:
        task_store.update(task_id, status="waiting_approval", progress=70, message="Approval required before execution.")
        event_manager.publish("approval_required", "waiting_approval", "Action requires approval.", task_id=task_id, agent_id=agent_name, progress=70)
    elif result.get("success"):
        task_store.update(task_id, status="completed", progress=100, message="Task completed.")
        event_manager.publish("task_completed", "completed", "Task completed.", task_id=task_id, agent_id=agent_name, progress=100)
        app_logger.info("Agent execute completed: agent=%s task=%s", agent_name, task_id)
    else:
        task_store.update(task_id, status="failed", progress=100, message="Task failed.", error_type="AgentExecutionError")
        event_manager.publish("task_failed", "failed", "Task failed.", task_id=task_id, agent_id=agent_name, progress=100)
        app_logger.error("Agent execute failed: agent=%s task=%s error=%s", agent_name, task_id, result.get("error") or result)
    return jsonify(result)


@app.get("/api/permissions/pending")
def permissions_pending():
    return jsonify({"pending": permissions.list_pending(), "history": permissions.history(30)})


@app.get("/api/traces/recent")
def agent_traces_recent():
    try:
        limit = min(max(int(request.args.get("limit", 20)), 1), 100)
        return jsonify({"traces": agent_trace_store.recent(limit)})
    except Exception as error:
        return jsonify({"error": f"Could not read local agent traces: {error}"}), 500


@app.post("/api/permissions/<action_id>/approve")
def permissions_approve(action_id):
    approved = permissions.approve(action_id)
    if not approved.get("success"):
        return jsonify(approved), 404

    action = approved["action"]
    action_name = action["action"]
    payload = action["payload"]
    try:
        if action_name == "open_app":
            executed = agent.tools.open_app(payload["app"])
        elif action_name == "open_folder":
            folder_map = {
                "downloads": os.path.expandvars(r"%USERPROFILE%\Downloads"),
                "documents": os.path.expandvars(r"%USERPROFILE%\Documents"),
                "desktop": os.path.expandvars(r"%USERPROFILE%\Desktop"),
                "pictures": os.path.expandvars(r"%USERPROFILE%\Pictures"),
                "videos": os.path.expandvars(r"%USERPROFILE%\Videos"),
            }
            executed = agent.tools.open_folder(folder_map[payload["folder"]])
        elif action_name == "open_url":
            executed = agent.tools.open_url(payload["url"])
        elif action_name == "browser_search":
            executed = agent.tools.browser_search(payload["query"])
        elif action_name == "create_folder":
            executed = desktop_automation.create_folder(payload["path"])
        elif action_name == "create_file":
            executed = desktop_automation.create_file(payload["path"], payload.get("content", ""))
        elif action_name == "search_directory":
            executed = desktop_automation.search_directory(payload["path"], payload.get("pattern", ""), int(payload.get("limit", 100)))
        elif action_name == "capture_screenshot":
            executed = desktop_automation.screenshot(payload.get("path"))
        elif action_name == "capture_camera":
            executed = desktop_automation.capture_camera(payload.get("path"))
        elif action_name == "analyze_camera":
            executed = desktop_automation.analyze_camera(payload.get("path"))
        elif action_name == "scrape_jobs":
            from app.core.jarvis_suite import JarvisSuite
            executed = JarvisSuite().scrape_and_log_jobs(payload.get("role", "Data Analyst"), payload.get("location", "Coimbatore, Tamil Nadu, India"), payload.get("site", "linkedin"))
        elif action_name == "analyze_screen":
            from app.core.jarvis_suite import JarvisSuite
            executed = JarvisSuite().analyze_screen(payload.get("prompt", ""))
        elif action_name == "os_control":
            from app.core.jarvis_suite import JarvisSuite
            executed = JarvisSuite().system_control(payload.get("command", ""))
        elif action_name == "query_vault":
            from app.core.jarvis_suite import JarvisSuite
            executed = JarvisSuite().query_vault(payload.get("question", ""))
        elif action_name == "read_file":
            executed = desktop_automation.read_file(payload["path"])
        else:
            return jsonify({"success": False, "error": "Action execution is not implemented."}), 400

        if isinstance(executed, dict):
            if action_name == "scrape_jobs":
                jobs = executed.get("jobs", [])
                logged = executed.get("logged_to_excel", 0)
                if jobs:
                    lines = [f"Found {len(jobs)} {executed.get('role', 'jobs')} in {executed.get('location', '')} (logged {logged} to Excel):"]
                    for idx, j in enumerate(jobs[:6], 1):
                        lines.append(f"{idx}. {j.get('title')} — {j.get('company')} ({j.get('url')})")
                    executed["spoken"] = f"Found {len(jobs)} jobs for {executed.get('role')} in {executed.get('location')} and saved {logged} new roles to your Excel tracker."
                    executed["reply"] = "\n".join(lines)
                else:
                    executed["spoken"] = f"Opened {executed.get('site', 'LinkedIn')} search for {executed.get('role')} in {executed.get('location')}."
                    executed["reply"] = f"Search URL: {executed.get('search_url')}"
            elif action_name == "analyze_screen":
                ans = executed.get("analysis", "Screen analyzed.")
                executed["spoken"] = ans
                executed["reply"] = ans
            elif action_name == "analyze_camera":
                ans = executed.get("summary") or executed.get("identified_object") or "Camera analyzed."
                executed["spoken"] = ans
                executed["reply"] = ans
            elif action_name == "os_control":
                msg = executed.get("message", "Done.")
                executed["spoken"] = msg
                executed["reply"] = msg
            elif action_name == "query_vault":
                msg = executed.get("context") or executed.get("message", "Vault checked.")
                executed["spoken"] = "Here is what I found in your personal vault." if executed.get("context") else msg
                executed["reply"] = msg

        permissions._log("executed", action)
        return jsonify({"success": True, "executed": executed})
    except Exception as error:
        permissions._log("failed", {**action, "error": str(error)})
        return jsonify({"success": False, "error": str(error)}), 500


@app.post("/api/permissions/<action_id>/reject")
def permissions_reject(action_id):
    result = permissions.reject(action_id)
    status = 404 if not result.get("success") else 200
    return jsonify(result), status


@app.post("/api/permissions/<action_id>/cancel")
def permissions_cancel(action_id):
    result = permissions.cancel(action_id)
    status = 404 if not result.get("success") else 200
    return jsonify(result), status


@app.get("/api/research/status")
def research_status():
    session_id = request.args.get("session_id")
    try:
        return jsonify(internet_research_agent.get_status(session_id))
    except KeyError as error:
        return jsonify({"error": str(error)}), 404


@app.get("/api/research/report")
def research_report():
    report_path = str(request.args.get("path", "")).strip()
    if not report_path:
        return jsonify({"error": "Report path is required."}), 400

    try:
        base = os.path.abspath(os.path.join(BASE_DIR, "data", "reports"))
        resolved = os.path.abspath(report_path)
        if os.path.commonpath([base, resolved]) != base:
            return jsonify({"error": "Report path is outside the approved reports directory."}), 403
        if not os.path.isfile(resolved):
            return jsonify({"error": "Report file not found."}), 404
        return send_file(resolved, as_attachment=True)
    except Exception as error:
        return jsonify({"error": str(error)}), 400


@app.get("/api/documents")
def documents_list():
    return jsonify({"documents": document_library.list(), "knowledge_base": document_knowledge_base.status()})


@app.post("/api/documents/upload")
def documents_upload():
    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        return jsonify({"error": "Choose a document file to upload."}), 400
    try:
        record = document_library.add(uploaded)
        return jsonify({"success": True, "document": record, "message": "Document extracted locally. Confirm indexing to add it to the searchable library."}), 201
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except Exception as error:
        return jsonify({"error": f"Document processing failed: {error}"}), 422


@app.get("/api/documents/<document_id>/preview")
def documents_preview(document_id):
    try:
        extracted = document_library.preview(document_id)
        extracted["text"] = extracted["text"][:30000]
        return jsonify({"success": True, "document": extracted})
    except KeyError as error:
        return jsonify({"error": str(error)}), 404
    except Exception as error:
        return jsonify({"error": str(error)}), 400


@app.post("/api/documents/<document_id>/index")
def documents_index(document_id):
    data = request.get_json(silent=True) or {}
    if data.get("confirmed") is not True:
        return jsonify({"error": "Confirm indexing to store document chunks locally."}), 400
    try:
        result = document_library.index(document_id, confirmed=True)
        return jsonify({"success": True, **result, "knowledge_base": document_knowledge_base.status()})
    except KeyError as error:
        return jsonify({"error": str(error)}), 404
    except Exception as error:
        return jsonify({"error": f"Indexing failed: {error}"}), 503


@app.put("/api/documents/<document_id>")
def documents_replace(document_id):
    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        return jsonify({"error": "Choose a replacement document."}), 400
    confirmed = str(request.form.get("confirmed", "")).lower() in {"true", "1", "yes"}
    try:
        record = document_library.replace(document_id, uploaded, confirmed=confirmed)
        return jsonify({"success": True, "document": record, "message": "Document replaced locally. Confirm re-indexing to refresh its searchable chunks."})
    except KeyError as error:
        return jsonify({"error": str(error)}), 404
    except PermissionError as error:
        return jsonify({"error": str(error)}), 400
    except Exception as error:
        return jsonify({"error": f"Replacement failed: {error}"}), 422


@app.post("/api/documents/search")
def documents_search():
    data = request.get_json(silent=True) or {}
    query = str(data.get("query", "")).strip()
    try:
        hits = document_knowledge_base.search(query, document_ids=data.get("document_ids"), limit=8)
        return jsonify({"query": query, "results": hits})
    except Exception as error:
        return jsonify({"error": f"Local document search failed: {error}"}), 503


@app.post("/api/documents/ask")
def documents_ask():
    data = request.get_json(silent=True) or {}
    question = str(data.get("question", "")).strip()
    if not question:
        return jsonify({"error": "A document question is required."}), 400
    try:
        answer = document_analyzer.answer(question, document_ids=data.get("document_ids"), language=str(data.get("language", "auto")))
        return jsonify({"success": True, **answer})
    except Exception as error:
        return jsonify({"error": f"Document Q&A failed: {error}"}), 503


@app.post("/api/documents/compare")
def documents_compare():
    data = request.get_json(silent=True) or {}
    ids = data.get("document_ids") or []
    if not isinstance(ids, list) or len(ids) != 2 or ids[0] == ids[1]:
        return jsonify({"error": "Select exactly two different documents."}), 400
    result = document_agent.execute({"operation": "compare", "document_ids": ids})
    return jsonify(result.to_dict()), (200 if result.success else 422)


@app.delete("/api/documents/<document_id>")
def documents_delete(document_id):
    data = request.get_json(silent=True) or {}
    if data.get("confirmed") is not True:
        return jsonify({"error": "Explicit confirmation is required before deleting this document and its index."}), 400
    try:
        record = document_library.remove(document_id, confirmed=True)
        return jsonify({"success": True, "deleted": record["filename"]})
    except KeyError as error:
        return jsonify({"error": str(error)}), 404
    except Exception as error:
        return jsonify({"error": str(error)}), 400


@app.get("/api/events")
def events_stream():
    subscriber = event_manager.subscribe()

    def stream():
        try:
            while True:
                event = subscriber.get()
                yield UnifiedEventManager.format_sse(event)
        except GeneratorExit:
            event_manager.unsubscribe(subscriber)

    return Response(stream_with_context(stream()), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/events/history")
def events_history():
    return jsonify({"events": event_manager.history()})


@app.get("/api/tasks")
def tasks_list():
    return jsonify({"tasks": task_store.list()})


@app.get("/api/tasks/<task_id>")
def task_get(task_id):
    task = task_store.get(task_id)
    if not task:
        return jsonify({"error": "Task not found."}), 404
    return jsonify({"task": task})


@app.post("/api/tasks/<task_id>/cancel")
def task_cancel(task_id):
    cancelled = task_store.cancel(task_id)
    if not cancelled:
        return jsonify({"success": False, "error": "Task cannot be cancelled."}), 409
    event_manager.publish("task_cancelled", "cancelled", "Task cancelled by user.", task_id=task_id, progress=task_store.get(task_id)["progress"])
    return jsonify({"success": True, "task": task_store.get(task_id)})


@app.get("/api/system")
def system_status():
    return jsonify({"success": True, "system": system_monitor.get()})


@app.post("/api/desktop/request")
def desktop_request():
    data = request.get_json(silent=True) or {}
    action = str(data.get("action", "")).strip().lower()
    payload = dict(data.get("payload") or {})
    result = permissions.request_action(action, payload, str(data.get("reason") or "Requested from Desktop Control."))
    if not result.get("success"):
        return jsonify(result), 400
    pending = result["pending"]
    event_manager.publish("approval_required", "waiting_approval", "A desktop action requires approval.", data={"approval_id": pending["id"]})
    return jsonify({"success": True, "pending_action": pending})


@app.post("/api/desktop/read")
def desktop_read():
    data = request.get_json(silent=True) or {}
    try:
        return jsonify({"success": True, **desktop_automation.read_file(data.get("path", ""))})
    except Exception as error:
        return jsonify({"success": False, "error": str(error)}), 400


@app.post("/api/desktop/search")
def desktop_search():
    data = request.get_json(silent=True) or {}
    try:
        return jsonify({"success": True, **desktop_automation.search_directory(data.get("path", ""), data.get("pattern", ""), int(data.get("limit", 100)))})
    except Exception as error:
        return jsonify({"success": False, "error": str(error)}), 400


@app.post("/api/desktop/screenshot")
def desktop_screenshot():
    data = request.get_json(silent=True) or {}
    action = permissions.request_action("capture_screenshot", {"path": data.get("directory") or os.path.join(BASE_DIR, "data", "screenshots")}, "Capture an image of the current screen.")
    if not action.get("success"):
        return jsonify(action), 400
    event_manager.publish("approval_required", "waiting_approval", "Screen capture requires approval.", data={"approval_id": action["pending"]["id"]})
    return jsonify({"success": True, "pending_action": action["pending"]})


@app.post("/api/voice/listen")
def voice_listen():
    data = request.get_json(silent=True) or {}
    if data.get("enabled") is not True:
        app_logger.warning("Voice listen rejected: microphone consent missing")
        return jsonify({"success": False, "error": "Microphone consent is required."}), 400
    try:
        app_logger.info("Voice listen started for %s seconds", data.get("seconds", 8))
        from app.stt import SpeechRecognizer
        recognizer = SpeechRecognizer(record_seconds=max(3, min(int(data.get("seconds", 8)), 15)))
        text = recognizer.listen_and_transcribe()
        app_logger.info("Voice transcription completed: %r", text)
        return jsonify({"success": True, "text": text})
    except Exception as error:
        app_logger.exception("Voice listen failed")
        return jsonify({"success": False, "error": str(error)}), 503


@app.post("/api/voice/stop")
def voice_stop():
    try:
        from app.tts import get_tts
        get_tts().stop()
    except Exception:
        pass
    return jsonify({"success": True, "spoken": False})


@app.get("/api/logs")
def logs():
    limit = max(1, min(int(request.args.get("limit", 200)), 1000))
    try:
        lines = Path(LOG_FILE).read_text(encoding="utf-8", errors="replace").splitlines()
        return jsonify({"success": True, "log_file": LOG_FILE, "lines": lines[-limit:]})
    except Exception as error:
        app_logger.exception("Failed to read application log")
        return jsonify({"success": False, "error": str(error)}), 500




@app.post("/api/glasses/analyze")
def glasses_analyze():
    from app.core.jarvis_suite import JarvisSuite
    s = JarvisSuite()
    tl = request.form.get("target_lang") or (request.json.get("target_lang") if request.is_json else "Tamil")
    tx = request.form.get("text") or (request.json.get("text") if request.is_json else "")
    ip = None
    if "frame" in request.files:
        f = request.files["frame"]
        ip = s.captures_dir / f"glasses-{datetime.now().strftime('%Y%m%d-%H%M%S')}.jpg"
        f.save(str(ip))
    return jsonify(s.glasses_process(image_path=ip, text=tx, target_lang=tl))




@app.get("/admin")
def admin_console():
    return '''<!doctype html>
<html><head><meta charset="utf-8"><title>FRIDAY // Self-Healing Admin Console</title>
<style>
body{background:#070d19;color:#e2e8f0;font-family:Consolas,monospace;margin:0;padding:24px}
.wrap{max-width:960px;margin:auto}
h1{color:#38bdf8;font-size:20px;letter-spacing:1px}
textarea{width:100%;height:110px;background:#0f172a;color:#f8fafc;border:1px solid #334155;border-radius:8px;padding:12px;font-family:inherit;font-size:14px}
.row{display:flex;gap:12px;align-items:center;margin:12px 0;flex-wrap:wrap}
input,button{background:#0f172a;color:#38bdf8;border:1px solid #38bdf8;border-radius:6px;padding:8px 14px;font-family:inherit;cursor:pointer}
button.primary{background:#0284c7;color:#fff;border:none;font-weight:bold}
button.stop{border-color:#f43f5e;color:#f43f5e}
#log{background:#020617;border:1px solid #1e293b;border-radius:8px;padding:14px;height:400px;overflow-y:auto;white-space:pre-wrap;font-size:13px;line-height:1.5}
.ok{color:#34d399}.err{color:#fb7185}.info{color:#38bdf8}
</style></head><body><div class="wrap">
<h1>FRIDAY // ADMIN SELF-HEALING FIX LOOP</h1>
<p style="color:#94a3b8;font-size:13px">Describe the bug or feature requirement. FRIDAY analyzes the target file, applies a backed-up patch, runs verification tests, and loops until all checks pass.</p>
<textarea id="prompt" placeholder="Describe what you want FRIDAY to fix or build..."></textarea>
<div class="row">
  <label>Target File: <input id="target_file" value="app/core/jarvis_suite.py" style="width:230px"></label>
  <label>Verify Cmd: <input id="verify_cmd" value=".venv\Scripts\python.exe -m py_compile app/core/jarvis_suite.py" style="width:330px"></label>
  <label>Max Loops: <input id="max_loops" type="number" value="3" min="1" max="5" style="width:55px"></label>
</div>
<div class="row">
  <button class="primary" onclick="runLoop()">START AUTO-FIX LOOP</button>
  <button class="stop" onclick="stopLoop()">STOP</button>
  <button class="primary" style="background:#059669" onclick="runLoop('/api/admin/browser_loop')">RUN GOOGLE AI MODE BROWSER LOOP</button><button onclick="openAiTab()">OPEN GOOGLE AI TAB</button>
</div>
<div id="log">Ready.</div>
</div>
<script>
let abortFlag = false;
function log(msg, cls='info'){const el=document.getElementById('log');el.innerHTML+=`<div class="${cls}">${String(msg).replace(/</g,'&lt;')}</div>`;el.scrollTop=el.scrollHeight;}
function stopLoop(){abortFlag=true;log('[STOP] Halting after current step...','err');}
function openAiTab(){const q=encodeURIComponent(document.getElementById('prompt').value||'Python fix');window.open('https://google.com');}
async function runLoop(endpoint="/api/admin/fix_step"){
  abortFlag=false;
  const prompt=document.getElementById('prompt').value.trim();
  const target_file=document.getElementById('target_file').value.trim();
  const verify_cmd=document.getElementById('verify_cmd').value.trim();
  const max_loops=parseInt(document.getElementById('max_loops').value||'3',10);
  if(!prompt){log('Enter a requirement prompt first.','err');return;}
  document.getElementById('log').innerHTML='';
  let lastError='';
  for(let i=1;i<=max_loops;i++){
    if(abortFlag)break;
    log(`=== ITERATION ${i}/${max_loops} ===`,'info');
    const res=await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prompt,target_file,verify_cmd,last_error:lastError,iteration:i})});
    const data=await res.json();
    log(data.status_msg||'Step finished', data.passed?'ok':'err');
    if(data.verify_output)log(data.verify_output, data.passed?'ok':'err');
    if(data.passed){log('REQUIREMENT VERIFIED & COMPLETED!','ok');break;}
    lastError=data.verify_output||data.status_msg||'Verification failed';
  }
}
</script></body></html>'''

@app.post("/api/admin/fix_step")
def admin_fix_step():
    import ollama, subprocess, shutil
    data = request.get_json(silent=True) or {}
    prompt = str(data.get("prompt", "")).strip()
    rel_file = str(data.get("target_file", "app/core/jarvis_suite.py")).strip()
    verify_cmd = str(data.get("verify_cmd", "")).strip()
    last_error = str(data.get("last_error", "")).strip()
    iteration = int(data.get("iteration", 1))

    base = Path(__file__).resolve().parent.parent
    target = (base / rel_file).resolve()
    if not str(target).startswith(str(base)) or not target.exists():
        return jsonify({"passed": False, "status_msg": f"Invalid or missing target file: {rel_file}"})

    bdir = base / "data" / "backups" / "admin_loop"
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(target, bdir / f"{target.name}.iter{iteration}.bak")

    current_code = target.read_text(encoding="utf-8")
    sys_msg = (
        "You are an expert Python engineer fixing a local codebase. "
        "Return ONLY the complete updated Python file inside a single ```python ... ``` block. "
        "Preserve all existing imports, classes, and functions unless directly modified by the requirement."
    )
    user_msg = f"REQUIREMENT:\n{prompt}\n\nPREVIOUS VERIFICATION ERROR (if any):\n{last_error or 'None'}\n\nCURRENT FILE ({rel_file}):\n```python\n{current_code}\n```"
    try:
        resp = ollama.chat(model="qwen3:8b", messages=[{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}])
        raw = str(resp.get("message", {}).get("content", ""))
        m = re.search(r"```python\s*(.*?)```", raw, re.DOTALL)
        updated = m.group(1).strip() if m else ""
        if len(updated) < 40:
            return jsonify({"passed": False, "status_msg": "Model did not return valid Python code block.", "verify_output": raw[:400]})
        target.write_text(updated + "\n", encoding="utf-8")
    except Exception as err:
        return jsonify({"passed": False, "status_msg": f"LLM generation error: {err}"})

    if not verify_cmd:
        verify_cmd = f'.venv\\Scripts\\python.exe -m py_compile "{rel_file}"'

    proc = subprocess.run(verify_cmd, shell=True, cwd=str(base), capture_output=True, text=True, timeout=45)
    out = (proc.stdout + "\n" + proc.stderr).strip()
    passed = (proc.returncode == 0)
    if not passed:
        shutil.copy2(bdir / f"{target.name}.iter{iteration}.bak", target)
    return jsonify({
        "passed": passed,
        "status_msg": f"Patch applied to {rel_file} -> Verification exit code: {proc.returncode}",
        "verify_output": out or "All checks passed with 0 errors."
    })




@app.post("/api/admin/browser_loop")
def admin_browser_loop():
    import subprocess, shutil, time
    from playwright.sync_api import sync_playwright

    data = request.get_json(silent=True) or {}
    prompt = str(data.get("prompt", "")).strip()
    rel_file = str(data.get("target_file", "app/core/jarvis_suite.py")).strip()
    verify_cmd = str(data.get("verify_cmd", "")).strip()
    last_error = str(data.get("last_error", "")).strip()
    iteration = int(data.get("iteration", 1))

    base = Path(__file__).resolve().parent.parent
    target = (base / rel_file).resolve()
    if not str(target).startswith(str(base)) or not target.exists():
        return jsonify({"passed": False, "status_msg": f"Invalid target file: {rel_file}"})

    bdir = base / "data" / "backups" / "admin_loop"
    bdir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(target, bdir / f"{target.name}.browser_iter{iteration}.bak")

    current_code = target.read_text(encoding="utf-8")
    full_prompt = (
        f"You are fixing Python file `{rel_file}`.\n"
        f"REQUIREMENT: {prompt}\n"
        f"PREVIOUS TERMINAL OUTPUT / ERROR: {last_error or 'None (First attempt)'}\n"
        f"Reply with ONLY the complete fixed Python code inside a ```python code block.\n\n"
        f"CURRENT CODE:\n```python\n{current_code[:12000]}\n```"
    )

    profile_dir = base / "data" / "chrome_admin_profile"
    profile_dir.mkdir(parents=True, exist_ok=True)

    ai_reply = ""
    extracted_code = ""
    try:
        with sync_playwright() as pw:
            ctx = pw.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                headless=False,
                args=["--disable-blink-features=AutomationControlled"],
            )
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            ai_url = "https://google.com"
            if "google.com" not in page.url:
                page.goto(ai_url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(2000)

            # Find Google AI Mode input box (textarea or contenteditable)
            box = page.locator("textarea, div[contenteditable='true'], input[type='text']").first
            box.wait_for(state="visible", timeout=20000)
            box.click()
            box.fill(full_prompt)
            page.keyboard.press("Enter")

            # Wait up to 45s for Google AI Mode to finish streaming response
            page.wait_for_timeout(12000)
            prev_len = 0
            for _ in range(12):
                page.wait_for_timeout(2500)
                blocks = page.locator("pre code, code").all_inner_texts()
                joined = "\n".join(blocks)
                if len(joined) > 80 and len(joined) == prev_len:
                    break
                prev_len = len(joined)

            blocks = page.locator("pre code, code").all_inner_texts()
            code_candidates = [b.strip() for b in blocks if ("def " in b or "import " in b) and len(b.strip()) > 60]
            if code_candidates:
                extracted_code = max(code_candidates, key=len)
            ai_reply = page.locator("main").inner_text()[:1500] if page.locator("main").count() else ""
            ctx.close()
    except Exception as err:
        return jsonify({"passed": False, "status_msg": f"Browser AI Mode step error: {err}", "verify_output": ai_reply})

    if not extracted_code:
        return jsonify({
            "passed": False,
            "status_msg": "No complete Python code block extracted from Google AI Mode tab (sign in to Google in the opened browser window if prompted).",
            "verify_output": ai_reply[:600],
        })

    target.write_text(extracted_code + "\n", encoding="utf-8")

    if not verify_cmd:
        verify_cmd = f'.venv\\Scripts\\python.exe -m py_compile "{rel_file}"'

    proc = subprocess.run(verify_cmd, shell=True, cwd=str(base), capture_output=True, text=True, timeout=45)
    term_out = (proc.stdout + "\n" + proc.stderr).strip()
    passed = (proc.returncode == 0)
    if not passed:
        shutil.copy2(bdir / f"{target.name}.browser_iter{iteration}.bak", target)

    return jsonify({
        "passed": passed,
        "status_msg": f"[Browser AI Mode] Applied code to {rel_file} -> Terminal exit code: {proc.returncode}",
        "verify_output": term_out or "Verification passed (exit code 0). Result will be sent back if loop continues.",
    })


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=False)
