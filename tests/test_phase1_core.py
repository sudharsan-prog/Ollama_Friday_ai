import tempfile
from pathlib import Path

from app.core.permissions import PermissionManager
from app.core.agent_router import AgentRouter


def test_permission_pending_approval_and_rejection():
    with tempfile.TemporaryDirectory() as directory:
        manager = PermissionManager(Path(directory) / "history.json")
        pending = manager.request_action("open_app", {"app": "chrome"}, "Open browser")

        assert pending["success"] is True
        assert manager.list_pending()

        action_id = pending["pending"]["id"]
        rejected = manager.reject(action_id)
        assert rejected["success"] is True
        assert manager.list_pending() == []


def test_permission_rejects_unknown_app():
    with tempfile.TemporaryDirectory() as directory:
        manager = PermissionManager(Path(directory) / "history.json")
        result = manager.request_action("open_app", {"app": "unknown-malware"})
        assert result["success"] is False


def test_router_deterministic_web_and_desktop_routes():
    router = AgentRouter(model="qwen3:8b", host="http://127.0.0.1:11434")

    search = router.classify("search for latest AI news")
    assert search["success"] is True
    assert search["agent"] == "web_research"

    desktop = router.classify("open chrome")
    assert desktop["success"] is True
    assert desktop["agent"] == "desktop_control"


def test_router_rejects_empty_request():
    router = AgentRouter(model="qwen3:8b", host="http://127.0.0.1:11434")
    result = router.classify("")
    assert result["needs_clarification"] is True
