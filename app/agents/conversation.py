from typing import Any, Dict

from app.core.agent_interface import AgentInterface, AgentResult


class ConversationAgent(AgentInterface):
    name = "conversation"
    description = "General FRIDAY conversation"

    def __init__(self, friday_agent):
        self.friday = friday_agent

    def validate_input(self, payload: Dict[str, Any]):
        if not str(payload.get("message", "")).strip():
            return "A conversation message is required."
        return None

    def execute(self, payload: Dict[str, Any]) -> AgentResult:
        error = self.validate_input(payload)
        if error:
            return AgentResult(False, self.name, "", error=error)
        try:
            response = self.friday.handle(payload["message"], language=payload.get("language", "auto"))
            return AgentResult(True, self.name, str(response), {"language": payload.get("language", "auto")})
        except Exception as error:
            return AgentResult(False, self.name, "", error=str(error))
