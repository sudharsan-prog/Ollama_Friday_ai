"""Default-deny capability checks for the FRIDAY web agent dispatcher.

This policy protects dispatch boundaries. Agent-specific approval (for example,
opening a desktop target) still happens in the agent itself.
"""

from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class CapabilityDecision:
    allowed: bool
    required: Tuple[str, ...] = ()
    requires_approval: bool = False
    reason: str = ""


class CapabilityPolicy:
    """Allow only explicitly paired agents/tools and report required grants."""

    READ_ONLY = {
        ("conversation", "answer"): ("inference:local",),
        ("web_research", "search_web"): ("network:fetch", "inference:local"),
        ("tnreginet", "tnreginet_research"): ("network:fetch", "inference:local"),
        ("document_analysis", "analyze_document"): (
            "filesystem:read", "memory:read", "inference:local",
        ),
    }
    APPROVAL_GATED = {
        ("browser_control", "open_url"): ("system:open",),
        ("browser_control", "open_app"): ("system:open",),
        ("browser_control", "open_folder"): ("system:open",),
        ("desktop_control", "open_url"): ("system:open",),
        ("desktop_control", "open_app"): ("system:open",),
        ("desktop_control", "open_folder"): ("system:open",),
        ("desktop_control", "capture_camera"): ("system:open",),
        ("desktop_control", "analyze_camera"): ("system:open",), ("desktop_control", "scrape_jobs"): ("system:open",), ("desktop_control", "analyze_screen"): ("system:open",), ("desktop_control", "os_control"): ("system:open",), ("desktop_control", "query_vault"): ("system:open",), ("desktop_control", "live_weather"): ("system:open",), ("desktop_control", "window_control"): ("system:open",),
    }

    def authorize(self, agent: str, tool: str, payload: Dict = None) -> CapabilityDecision:
        pair = (str(agent or ""), str(tool or ""))
        payload = payload if isinstance(payload, dict) else {}

        if pair in self.READ_ONLY:
            if pair[0] == "document_analysis" and str(payload.get("operation", "answer")) in {"index", "remove", "delete", "replace"}:
                return CapabilityDecision(False, reason="Document library mutations must use their separate confirmation-protected endpoints.")
            return CapabilityDecision(True, self.READ_ONLY[pair])

        if pair in self.APPROVAL_GATED:
            return CapabilityDecision(True, self.APPROVAL_GATED[pair], requires_approval=True)

        return CapabilityDecision(False, reason="This agent/tool combination is not enabled by FRIDAY's local capability policy.")
