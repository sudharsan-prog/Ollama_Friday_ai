"""Common interface for FRIDAY agents."""

from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class AgentResult:
    success: bool
    agent: str
    response: str
    data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "agent": self.agent,
            "response": self.response,
            "data": self.data,
            "error": self.error,
        }


class AgentInterface:
    name = "base"
    description = "Base FRIDAY agent"
    permission_required = False

    def validate_input(self, payload: Dict[str, Any]) -> Optional[str]:
        if not isinstance(payload, dict):
            return "Input must be a JSON object."
        return None

    def execute(self, payload: Dict[str, Any]) -> AgentResult:
        raise NotImplementedError
