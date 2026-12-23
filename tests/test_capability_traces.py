from app.core.agent_interface import AgentResult
from app.core.agent_router import AgentRouter
from app.core.capabilities import CapabilityPolicy
from app.core.execution_system import AgentExecutionSystem
from app.core.trace_store import AgentTraceStore


def test_capability_policy_denies_unknown_agent_tool_pairs():
    policy = CapabilityPolicy()
    assert policy.authorize("conversation", "answer").allowed
    assert not policy.authorize("conversation", "open_app").allowed
    assert not policy.authorize("coding_assistant", "modify_source").allowed


def test_mutating_document_operations_require_separate_confirmation():
    decision = CapabilityPolicy().authorize(
        "document_analysis", "analyze_document", {"operation": "delete"}
    )
    assert not decision.allowed
    assert "confirmation" in decision.reason


def test_desktop_capabilities_are_marked_approval_gated():
    decision = CapabilityPolicy().authorize("desktop_control", "open_app")
    assert decision.allowed
    assert decision.requires_approval
    assert decision.required == ("system:open",)


def test_router_rejects_mismatched_agent_and_tool():
    router = AgentRouter(model="unused", host="unused")
    result = router.validate({
        "agent": "conversation",
        "tool": "open_app",
        "payload": {"app": "notepad"},
        "confidence": 0.99,
        "needs_clarification": False,
    })
    assert result["needs_clarification"]
    assert result["agent"] is None


def test_trace_store_records_metadata_without_prompt_content(tmp_path):
    store = AgentTraceStore(tmp_path / "traces.sqlite3")
    trace_id = store.record(
        agent="conversation",
        tool="answer",
        outcome="success",
        required_capabilities=["inference:local"],
        duration_ms=23,
        input_length=47,
    )
    traces = store.recent()
    assert store.count() == 1
    assert traces[0]["trace_id"] == trace_id
    assert traces[0]["input_length"] == 47
    assert "prompt" not in traces[0]


def test_trace_store_history_is_append_only(tmp_path):
    store = AgentTraceStore(tmp_path / "traces.sqlite3")
    store.record(agent="conversation", tool="answer", outcome="success")
    with store._connect() as connection:
        try:
            connection.execute("DELETE FROM agent_traces")
        except Exception as error:
            assert "append-only" in str(error)
        else:
            raise AssertionError("Expected the append-only trigger to reject deletion")


def test_dispatcher_denies_before_agent_and_records_trace(tmp_path):
    class MustNotRun:
        def execute(self, _payload):
            raise AssertionError("denied agent must not run")

    policy = CapabilityPolicy()
    traces = AgentTraceStore(tmp_path / "traces.sqlite3")
    system = AgentExecutionSystem(
        friday=None, lucky=None, permissions=None,
        capability_policy=policy, trace_store=traces,
    )
    system.agents["conversation"] = MustNotRun()
    result = system.execute("conversation", {"tool": "open_app", "message": "private query"})
    assert result["success"] is False
    assert result["data"]["trace_id"]
    assert traces.recent()[0]["outcome"] == "denied"
    assert "private query" not in str(traces.recent())


def test_dispatcher_records_successful_agent_execution(tmp_path):
    class FakeConversation:
        def execute(self, _payload):
            return AgentResult(True, "conversation", "done", data={"safe": True})

    traces = AgentTraceStore(tmp_path / "traces.sqlite3")
    system = AgentExecutionSystem(
        friday=None, lucky=None, permissions=None,
        trace_store=traces,
    )
    system.agents["conversation"] = FakeConversation()
    result = system.execute("conversation", {"tool": "answer", "message": "private question"})
    assert result["success"] is True
    assert result["data"]["capabilities"] == ["inference:local"]
    assert result["data"]["trace_id"]
    assert traces.recent()[0]["outcome"] == "success"
    assert "private question" not in str(traces.recent())


def test_dispatcher_keeps_desktop_action_approval_gated(tmp_path):
    class CaptureDesktop:
        def __init__(self):
            self.payload = None

        def execute(self, payload):
            self.payload = payload
            return AgentResult(True, "desktop_control", "Pending approval", data={"requires_approval": True})

    capture = CaptureDesktop()
    system = AgentExecutionSystem(friday=None, lucky=None, permissions=None)
    system.agents["desktop_control"] = capture
    result = system.execute("desktop_control", {"tool": "open_app", "app": "notepad", "message": "open notepad"})
    assert result["success"]
    assert result["data"]["approval_required"] is True
    assert capture.payload == {"action": "open_app", "app": "notepad"}


def test_recent_trace_endpoint_returns_only_local_execution_metadata(tmp_path, monkeypatch):
    from app import web

    store = AgentTraceStore(tmp_path / "endpoint-traces.sqlite3")
    store.record(agent="conversation", tool="answer", outcome="success", input_length=12)
    monkeypatch.setattr(web, "agent_trace_store", store)
    response = web.app.test_client().get("/api/traces/recent?limit=5")
    assert response.status_code == 200
    assert len(response.json["traces"]) == 1
    assert "prompt" not in response.json["traces"][0]
