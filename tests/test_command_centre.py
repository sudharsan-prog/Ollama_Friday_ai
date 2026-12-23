import tempfile
from pathlib import Path

from app.core.events import UnifiedEventManager
from app.core.task_store import TaskStore
from app.core.system_monitor import SystemMonitor
from app.core.desktop_tools import DesktopAutomation
from app.core.permissions import PermissionManager


def test_event_manager_structured_event_and_history():
    events = UnifiedEventManager()
    subscriber = events.subscribe()
    event = events.publish("task_started", "queued", "Started", task_id="task-1", agent_id="conversation", progress=5)
    assert subscriber.get()["event_id"]
    assert event["task_id"] == "task-1"
    assert event["agent_id"] == "conversation"
    assert event["timestamp"]
    assert events.history()[0]["event_type"] == "task_started"


def test_task_store_cancel_and_restart_recovery():
    with tempfile.TemporaryDirectory() as directory:
        store = TaskStore(Path(directory) / "tasks.sqlite3")
        task_id = store.create("conversation", "answer", "Hello")
        store.update(task_id, status="running", progress=40)
        assert store.cancel(task_id)
        assert store.get(task_id)["status"] == "cancelled"

        second_id = store.create("web_research", "search_web")
        store.update(second_id, status="running", progress=50)
        reloaded = TaskStore(store.path)
        assert reloaded.get(second_id)["status"] == "interrupted"


def test_system_monitor_returns_safe_fields():
    status = SystemMonitor().get()
    assert "cpu_percent" in status
    assert "ram_percent" in status
    assert "disk_percent" in status
    assert "internet" in status


def test_desktop_tools_reject_outside_and_arbitrary_app(tmp_path):
    desktop = DesktopAutomation([tmp_path])
    try:
        desktop.open_application("unknown-malware")
        assert False
    except PermissionError:
        pass
    try:
        desktop.read_file(tmp_path.parent / "outside.txt")
        assert False
    except PermissionError:
        pass


def test_desktop_file_operations_are_restricted(tmp_path):
    desktop = DesktopAutomation([tmp_path])
    created = desktop.create_file(tmp_path / "hello.txt", "hello")
    assert created["status"] == "created"
    read = desktop.read_file(tmp_path / "hello.txt")
    assert read["text"] == "hello"


def test_desktop_request_requires_permission(tmp_path):
    manager = PermissionManager(Path(tmp_path) / "history.json")
    denied = manager.request_action("run_script", {"path": "test.py"}, "Run script")
    assert denied["success"] is False
    pending = manager.request_action("open_app", {"app": "chrome"}, "Open browser")
    assert pending["success"] is True


def test_sse_and_status_routes_exist():
    from app import web
    client = web.app.test_client()
    response = client.get("/api/status")
    assert response.status_code == 200
    assert "system" in response.json
    assert "tasks" in response.json
    history = client.get("/api/events/history")
    assert history.status_code == 200
