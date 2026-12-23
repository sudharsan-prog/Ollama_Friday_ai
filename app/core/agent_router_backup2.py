"""Central Phase 1 intent router for FRIDAY."""

import json
import re
from typing import Dict, Optional

import ollama


class AgentRouter:
    VALID_AGENTS = {
        "conversation",
        "web_research",
        "browser_control",
        "document_analysis",
        "tnreginet",
        "desktop_control",
        "coding_assistant",
        "image_generation",
        "file_management",
    }
    AGENT_TOOLS = {
        "conversation": {"answer"},
        "web_research": {"search_web"},
        "browser_control": {"open_url"},
        "desktop_control": {"open_app", "open_folder", "open_url"},
        "document_analysis": {"analyze_document"},
        "tnreginet": {"tnreginet_research"},
        "coding_assistant": {"modify_source"},
        "file_management": {"list_files"},
        "image_generation": {"generate_image"},
    }

    def __init__(self, model: str, host: str):
        self.model = model
        self.host = host

    def classify(self, text: str, language: str = "auto") -> Dict:
        text = str(text or "").strip()
        if not text:
            return {"success": False, "needs_clarification": True, "agent": None, "tool": None, "payload": {}, "confidence": 0.0, "message": "What would you like FRIDAY to do?"}

        deterministic = self._deterministic(text)
        if deterministic:
            return deterministic

        prompt = f"""Classify the user request for a local Windows AI agent.
Return only valid JSON with exactly these keys:
agent, tool, payload, confidence, needs_clarification.

Valid agent values: {sorted(self.VALID_AGENTS)}
Valid tool values: answer, search_web, open_url, open_app, open_folder, analyze_document, modify_source, list_files, generate_image.

Rules:
- browser_control for opening Chrome or URLs.
- web_research for searching and answering from internet evidence.
- desktop_control for approved laptop applications or folders.
- coding_assistant for source code work.
- document_analysis for PDF or document questions.
- tnreginet for public TNREGINET procedures, encumbrance certificates, guideline values, or property registration information.
- image_generation for creating images.
- file_management for local file operations.
- conversation for normal chat.
- Important or modifying actions must use an approval tool payload.
- If intent is unclear, needs_clarification must be true.

User language: {language}
User request: {text}
"""
        try:
            response = ollama.Client(host=self.host).chat(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                think=False,
                stream=False,
                options={"temperature": 0.05, "num_ctx": 2048, "num_predict": 180, "top_p": 0.8},
            )
            content = response["message"]["content"]
            parsed = self._parse_json(content)
            return self.validate(parsed)
        except Exception as error:
            return {"success": False, "needs_clarification": True, "agent": None, "tool": None, "payload": {}, "confidence": 0.0, "message": f"I could not classify the request because Ollama is unavailable: {error}"}

    def _deterministic(self, text: str) -> Optional[Dict]:
        normalized = text.lower().strip()

        # Remove FRIDAY/JARVIS wake phrases.
        normalized = re.sub(
            r"^(?:(?:hey|hi|hello|ok|okay)\s+)?(?:friday|jarvis)\b[\s,!.:-]*",
            "",
            normalized,
            flags=re.IGNORECASE,
        ).strip()

        # Recognize Camera commands and common misspellings.
        if re.match(
            r"^(?:open|launch|start|show)\s+(?:the\s+)?(?:camera|camara|webcam)\b",
            normalized,
        ):
            return self.validate({
                "agent": "desktop_control",
                "tool": "open_app",
                "payload": {
                    "app": "camera",
                    "reason": "Open the Windows Camera application.",
                },
                "confidence": 0.99,
                "needs_clarification": False,
            })

        if re.search(r"\b(tnreginet|encumbrance certificate|guideline value|property registration|registration procedure)\b", normalized):
            query = re.sub(r"\b(friday[, ]*|explain|tell me about|research|look up)\b", "", text, flags=re.I).strip()
            return self.validate({"agent": "tnreginet", "tool": "tnreginet_research", "payload": {"query": query or text}, "confidence": 0.99, "needs_clarification": False})

        document_context = re.search(r"\b(documents?|pdfs?|docx|spreadsheets?|uploaded file|this file|document library|registration date|property document|missing details|missing information|inconsisten)\b", normalized)
        if document_context:
            operation = "compare" if re.search(r"\bcompare\b", normalized) else "read" if re.search(r"\b(read|extract)\b", normalized) else "answer"
            return self.validate({"agent": "document_analysis", "tool": "analyze_document", "payload": {"operation": operation, "question": text}, "confidence": 0.96, "needs_clarification": False})

        if re.search(r"\b(search|find|look up|browse|research|compare|analyse|analyze|detailed report|prepare a report|à®¤à¯‡à®Ÿà¯|à®†à®¯à¯à®µà¯|à®’à®ªà¯à®ªà®¿à®Ÿà¯|à®‡à®£à¯ˆà®¯à®¤à¯à®¤à®¿à®²à¯)\b", normalized):
            query = re.sub(r"^(search for|search|find|look up|browse|research|prepare a detailed report about|prepare a report about|compare|à®¤à¯‡à®Ÿà¯|à®†à®¯à¯à®µà¯|à®’à®ªà¯à®ªà®¿à®Ÿà¯|à®‡à®£à¯ˆà®¯à®¤à¯à®¤à®¿à®²à¯)", "", normalized, flags=re.I).strip()
            return self.validate({"agent": "web_research", "tool": "search_web", "payload": {"query": query}, "confidence": 0.99, "needs_clarification": False})

        if re.search(r"^(open|launch|start|à®¤à®¿à®±)\s+(chrome|edge|notepad|calculator|explorer|vscode|code|visual studio code|word|excel|powerpoint|terminal|settings)", normalized):
            app_name = re.sub(r"^(open|launch|start|à®¤à®¿à®±)\s+(the\s+)?", "", normalized, flags=re.I).strip()
            app_alias = "vscode" if app_name in {"code", "visual studio code"} else app_name
            return self.validate({"agent": "desktop_control", "tool": "open_app", "payload": {"app": app_alias}, "confidence": 0.99, "needs_clarification": False})

        if re.search(r"^(open|à®¤à®¿à®±)\s+(downloads|documents|desktop|pictures|videos)", normalized):
            folder = re.sub(r"^(open|à®¤à®¿à®±)\s+(folder\s+)?", "", normalized, flags=re.I).strip()
            return self.validate({"agent": "desktop_control", "tool": "open_folder", "payload": {"folder": folder}, "confidence": 0.99, "needs_clarification": False})

        if re.search(r"https?://", normalized):
            url_match = re.search(r"https?://[^\s]+", text)
            if url_match:
                return self.validate({"agent": "browser_control", "tool": "open_url", "payload": {"url": url_match.group(0)}, "confidence": 0.99, "needs_clarification": False})

        return None

    @staticmethod
    def _parse_json(content: str) -> Dict:
        content = str(content).strip()
        content = re.sub(r"^```(?:json)?", "", content, flags=re.I).strip()
        content = re.sub(r"```$", "", content).strip()
        start = content.find("{")
        end = content.rfind("}")
        if start >= 0 and end >= start:
            content = content[start:end + 1]
        return json.loads(content)

    def validate(self, classification: Dict) -> Dict:
        if not isinstance(classification, dict):
            return {"success": False, "needs_clarification": True, "agent": None, "tool": None, "payload": {}, "confidence": 0.0, "message": "The request classification was invalid."}

        agent = classification.get("agent")
        tool = classification.get("tool")
        payload = classification.get("payload")
        confidence = classification.get("confidence", 0)
        needs_clarification = bool(classification.get("needs_clarification", False))

        if agent not in self.VALID_AGENTS:
            needs_clarification = True
        if not isinstance(payload, dict):
            payload = {}
        try:
            confidence = float(confidence)
        except Exception:
            confidence = 0.0

        valid_tools = {"answer", "search_web", "open_url", "open_app", "open_folder", "analyze_document", "tnreginet_research", "modify_source", "list_files", "generate_image"}
        if tool not in valid_tools:
            needs_clarification = True
        if agent in self.AGENT_TOOLS and tool not in self.AGENT_TOOLS[agent]:
            needs_clarification = True

        if needs_clarification or confidence < 0.55:
            return {"success": False, "needs_clarification": True, "agent": None, "tool": None, "payload": {}, "confidence": confidence, "message": "Please clarify which agent or action you want FRIDAY to use."}

        return {"success": True, "needs_clarification": False, "agent": agent, "tool": tool, "payload": payload, "confidence": confidence}
