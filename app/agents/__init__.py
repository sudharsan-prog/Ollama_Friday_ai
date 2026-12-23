"""FRIDAY modular agents."""

from .conversation import ConversationAgent
from .web_research import WebResearchAgent
from .desktop import DesktopAgent
from .not_implemented import NotImplementedAgent
from .tnreginet_agent import TNREGINETAgent

__all__ = ["ConversationAgent", "WebResearchAgent", "DesktopAgent", "NotImplementedAgent", "TNREGINETAgent"]
