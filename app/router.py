"""Deterministic intent routing for the Friday personal agent."""

import re
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Intent:
    name: str
    confidence: float
    command: Optional[str] = None


class AgentRouter:
    """Route requests to local tools before sending anything to an LLM."""

    def classify(self, text: str) -> Intent:
        normalized = text.strip().lower()

        if re.search(r"\b(what time|time now|நேரம்|மணி)\b", normalized):
            return Intent("time", 0.98)
        if re.search(r"\b(today's date|what is the date|இன்னைக்கு|இன்றைய தேதி)\b", normalized):
            return Intent("date", 0.98)
        if re.search(r"\b(calculate|compute|கணக்கிடு|கணக்கு)\b", normalized):
            return Intent("calculator", 0.96)
        if re.search(r"\b(search|find|browse|தேடு|இணையத்தில்)\b", normalized):
            return Intent("browser_search", 0.94)
        if re.search(r"^\s*(open|browse|திற)\s+https?://", normalized):
            return Intent("open_url", 0.97)
        if re.search(r"\b(remember|learn|நினைவில் வைத்துக்கொள்)\b", normalized):
            return Intent("memory_write", 0.92)
        if re.search(r"\b(what did|what do you remember|நினைவில் என்ன|என்ன நினைவில்)\b", normalized):
            return Intent("memory_query", 0.92)
        if re.search(r"\b(skill|tamil skill|திறன்)\b", normalized):
            return Intent("skill", 0.90)

        return Intent("llm", 0.50)

    def description(self) -> dict:
        return {
            "name": "Friday",
            "kind": "Tool-first personal agent",
            "deterministic_routes": [
                "time",
                "date",
                "calculator",
                "browser_search",
                "open_url",
                "memory_write",
                "memory_query",
                "skill",
            ],
            "llm_fallback": True,
        }
