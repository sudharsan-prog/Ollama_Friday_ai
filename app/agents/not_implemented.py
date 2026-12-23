from typing import Any, Dict

from app.core.agent_interface import AgentInterface, AgentResult


class NotImplementedAgent(AgentInterface):
    def __init__(self, name: str, description: str):
        self.name = name
        self.description = description

    def validate_input(self, payload: Dict[str, Any]):
        return None

    def execute(self, payload: Dict[str, Any]) -> AgentResult:
        return AgentResult(
            False,
            self.name,
            "",
            {"phase": "Phase 1 placeholder"},
            error=f"{self.description} is not enabled until its Phase 2 implementation.",
        )
