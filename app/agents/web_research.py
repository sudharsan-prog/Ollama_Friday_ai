from typing import Any, Dict

from app.core.agent_interface import AgentInterface, AgentResult


class WebResearchAgent(AgentInterface):
    name = "web_research"
    description = "Lucky browser search and evidence summary"

    def __init__(self, lucky, research_agent=None):
        self.lucky = lucky
        self.research_agent = research_agent

    def validate_input(self, payload: Dict[str, Any]):
        if len(str(payload.get("query", "")).strip()) < 2:
            return "A search query is required."
        if len(str(payload.get("query", ""))) > 300:
            return "Search query is too long."
        return None

    def execute(self, payload: Dict[str, Any]) -> AgentResult:
        error = self.validate_input(payload)
        if error:
            return AgentResult(False, self.name, "", error=error)
        try:
            query = payload["query"]
            detailed = any(word in query.lower() for word in (
                "research", "analyse", "analyze", "compare", "report", "detailed",
                "latest", "technology", "industry", "guidelines",
            ))
            if self.research_agent and detailed:
                return self.research_agent.execute(payload)

            answer = self.lucky.search(query, language=payload.get("language", "auto"))
            return AgentResult(True, self.name, answer, {"query": query})
        except Exception as error:
            return AgentResult(False, self.name, "", error=str(error))
