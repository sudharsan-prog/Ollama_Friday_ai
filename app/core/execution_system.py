"""FRIDAY agent registry and execution dispatcher."""

import time
from typing import Dict

from app.agents import ConversationAgent, WebResearchAgent, DesktopAgent, NotImplementedAgent
from app.documents.agent import DocumentAnalysisAgent
from app.core.capabilities import CapabilityPolicy


class AgentExecutionSystem:
    def __init__(self, friday, lucky, permissions, research_agent=None, document_agent=None,
                 tnreginet_agent=None, capability_policy=None, trace_store=None):
        self.permissions = permissions
        self.capability_policy = capability_policy or CapabilityPolicy()
        self.trace_store = trace_store
        self.agents = {
            "conversation": ConversationAgent(friday),
            "web_research": WebResearchAgent(lucky, research_agent),
            "browser_control": DesktopAgent(friday, permissions),
            "desktop_control": DesktopAgent(friday, permissions),
            "document_analysis": document_agent or NotImplementedAgent("document_analysis", "Document analysis"),
            "tnreginet": tnreginet_agent or NotImplementedAgent("tnreginet", "TNREGINET public information"),
            "coding_assistant": NotImplementedAgent("coding_assistant", "Coding assistant"),
            "image_generation": NotImplementedAgent("image_generation", "Image generation"),
            "file_management": NotImplementedAgent("file_management", "File management"),
        }

    def _record_trace(self, *, agent, tool, outcome, decision, duration_ms, input_length, error_type=None):
        if self.trace_store is None:
            return None
        try:
            return self.trace_store.record(
                agent=agent,
                tool=tool,
                outcome=outcome,
                required_capabilities=decision.required,
                approval_required=decision.requires_approval,
                duration_ms=duration_ms,
                input_length=input_length,
                error_type=error_type,
            )
        except Exception:
            # Telemetry must not turn a read-only request into a failed request.
            return None

    def execute(self, agent_name: str, payload: Dict):
        started = time.perf_counter()
        payload = dict(payload) if isinstance(payload, dict) else {}
        tool = str(payload.get("tool", "answer"))
        request_text = str(payload.get("message") or payload.get("query") or payload.get("question") or "")
        decision = self.capability_policy.authorize(agent_name, tool, payload)

        if not decision.allowed:
            trace_id = self._record_trace(
                agent=agent_name, tool=tool, outcome="denied", decision=decision,
                duration_ms=int((time.perf_counter() - started) * 1000),
                input_length=len(request_text),
            )
            result = {
                "success": False,
                "agent": agent_name,
                "response": "",
                "error": decision.reason,
                "data": {"tool": tool, "required_capabilities": list(decision.required)},
            }
            if trace_id:
                result["data"]["trace_id"] = trace_id
            return result

        agent = self.agents.get(agent_name)
        if not agent:
            result = {"success": False, "agent": agent_name, "response": "", "error": "Unknown agent."}
            trace_id = self._record_trace(
                agent=agent_name, tool=tool, outcome="unknown_agent", decision=decision,
                duration_ms=int((time.perf_counter() - started) * 1000),
                input_length=len(request_text), error_type="UnknownAgent",
            )
            if trace_id:
                result["data"] = {"trace_id": trace_id}
            return result

        if agent_name in {"browser_control", "desktop_control"}:
            if tool == "open_url":
                payload = {"action": "open_url", "url": payload.get("url", "")}
            elif tool == "open_app":
                payload = {"action": "open_app", "app": payload.get("app", "")}
            elif tool == "open_folder":
                payload = {"action": "open_folder", "folder": payload.get("folder", "")}
            elif tool == "capture_camera":
                payload = {"action": "capture_camera", "reason": payload.get("reason", "Capture photo from webcam.")}
            elif tool == "analyze_camera":
                payload = {"action": "analyze_camera", "reason": payload.get("reason", "Detect objects in webcam view using YOLOv8.")}
            elif tool == "scrape_jobs":
                payload = {"action": "scrape_jobs", "role": payload.get("role", "Data Analyst"), "location": payload.get("location", "Coimbatore, Tamil Nadu, India"), "site": payload.get("site", "linkedin")}
            elif tool == "window_control":
                payload = {"action": "window_control", "command": payload.get("command", "")}
            elif tool == "live_weather":
                payload = {"action": "live_weather", "city": payload.get("city", "Coimbatore")}
            elif tool == "analyze_screen":
                payload = {"action": "analyze_screen", "prompt": payload.get("prompt", "")}
            elif tool == "os_control":
                payload = {"action": "os_control", "command": payload.get("command", "")}
            elif tool == "query_vault":
                payload = {"action": "query_vault", "question": payload.get("question", "")}

        try:
            response = agent.execute(payload).to_dict()
        except Exception as error:
            response = {
                "success": False,
                "agent": agent_name,
                "response": "",
                "error": str(error),
                "data": {},
            }
            error_type = type(error).__name__
        else:
            error_type = None if response.get("success") else "AgentExecutionError"

        duration_ms = int((time.perf_counter() - started) * 1000)
        trace_id = self._record_trace(
            agent=agent_name,
            tool=tool,
            outcome="success" if response.get("success") else "failed",
            decision=decision,
            duration_ms=duration_ms,
            input_length=len(request_text),
            error_type=error_type,
        )
        data = response.get("data")
        if not isinstance(data, dict):
            data = {}
        data["capabilities"] = list(decision.required)
        data["approval_required"] = decision.requires_approval
        if trace_id:
            data["trace_id"] = trace_id
        response["data"] = data
        return response
