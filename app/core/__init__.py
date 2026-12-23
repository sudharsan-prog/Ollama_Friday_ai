"""FRIDAY Phase 1 core agent infrastructure."""

from .agent_interface import AgentInterface, AgentResult
from .permissions import PermissionManager
from .agent_router import AgentRouter

__all__ = ["AgentInterface", "AgentResult", "PermissionManager", "AgentRouter"]
