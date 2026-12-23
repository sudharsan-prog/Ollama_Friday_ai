"""Central Phase 1 intent router for FRIDAY."""

import json
import re
import urllib.parse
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
        "desktop_control": {"open_app", "open_folder", "open_url", "capture_camera", "analyze_camera", "scrape_jobs", "analyze_screen", "os_control", "query_vault", "window_control", "live_weather"},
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
            return {
                "success": True,
                "needs_clarification": True,
                "agent": None,
                "tool": None,
                "payload": {},
                "confidence": 0.0,
                "message": "What would you like FRIDAY to do?",
            }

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
                options={
                    "temperature": 0.05,
                    "num_ctx": 2048,
                    "num_predict": 180,
                    "top_p": 0.8,
                },
            )
            content = response["message"]["content"]
            parsed = self._parse_json(content)
            return self.validate(parsed)
        except Exception as error:
            return {
                "success": True,
                "needs_clarification": True,
                "agent": None,
                "tool": None,
                "payload": {},
                "confidence": 0.0,
                "message": f"I could not classify the request because Ollama is unavailable: {error}",
            }

    def _deterministic(self, text: str) -> Optional[Dict]:
        normalized = text.lower().strip()

        normalized = re.sub(
            r"^(?:(?:hey|hi|hello|ok|okay)\s+)?(?:friday|fridat|fridy|jarvis)\b[\s,!.:-]*",
            "",
            normalized,
            flags=re.IGNORECASE,
        ).strip()

        if re.search(
            r"\b(?:detect|identify|scan|analy[sz]e|find|what\s+is|show)\b.*\b(?:object|objects|camera|camara|webcam|front\s+of\s+me|in\s+camera)\b|\b(?:camera|camara|webcam)\b.*\b(?:detect|identify|scan|analy[sz]e|object|objects|find)\b",
            normalized,
        ):
            return self.validate({
                "agent": "desktop_control",
                "tool": "analyze_camera",
                "payload": {"reason": "Detect and analyze objects using the webcam ML model."},
                "confidence": 0.99,
                "needs_clarification": False,
            })

        if re.search(
            r"\b(?:capture\s+(?:me|photo|picture|image|selfie)|take\s+(?:a\s+)?(?:photo|picture|selfie|snap)|click\s+(?:a\s+)?(?:photo|picture|selfie))\b",
            normalized,
        ):
            return self.validate({
                "agent": "desktop_control",
                "tool": "capture_camera",
                "payload": {"reason": "Capture a photo using the webcam."},
                "confidence": 0.99,
                "needs_clarification": False,
            })

        if re.search(
            r"\b(?:open|launch|start|show|turn\s+on)\s+(?:the\s+)?(?:windows?\s+)?(?:camera|camara|webcam)\b",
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

        if re.search(r"\b(?:minimise|minimize|maximise|maximize|snap\s+left|snap\s+right|focus\s+(?:chrome|edge|code|notepad|explorer|spotify|excel)|close\s+(?:chrome|edge|notepad|spotify|excel|vlc))\b", normalized):
            return self.validate({"agent": "desktop_control", "tool": "window_control", "payload": {"command": text, "reason": "Control application window."}, "confidence": 0.99, "needs_clarification": False})

        if re.search(r"\b(?:weather|whether|wether|temperature|temp|forecast|climate)\b", normalized):
            return self.validate({"agent": "desktop_control", "tool": "live_weather", "payload": {"city": text, "reason": "Fetch live weather numbers."}, "confidence": 0.99, "needs_clarification": False})

        if re.search(r"\b(?:look\s+at|read|analy[sz]e|check|explain|debug|scan)\s+(?:my\s+|the\s+)?screen\b", normalized):
            return self.validate({"agent": "desktop_control", "tool": "analyze_screen", "payload": {"prompt": text, "reason": "Capture and analyze screen."}, "confidence": 0.99, "needs_clarification": False})
        if re.search(r"\b(?:volume|mute|unmute|brightness|battery|cpu|ram|system\s+status|system\s+info|lock\s+(?:pc|computer|screen|laptop))\b", normalized):
            return self.validate({"agent": "desktop_control", "tool": "os_control", "payload": {"command": text, "reason": "Execute OS control or telemetry."}, "confidence": 0.99, "needs_clarification": False})
        if re.search(r"\b(?:my\s+resume|my\s+notes|my\s+vault|from\s+vault|my\s+certificates)\b", normalized):
            return self.validate({"agent": "desktop_control", "tool": "query_vault", "payload": {"question": text, "reason": "Search personal vault."}, "confidence": 0.99, "needs_clarification": False})

        # Smart LinkedIn / Naukri / Indeed / Job Search Assistance
        job_site_match = re.search(r"\b(linkedin|naukri|indeed|glassdoor|internshala|wellfound)\b", normalized)
        is_job_query = bool(re.search(r"\b(jobs?|hiring|vacanc(?:y|ies)|openings?|internships?|recruit(?:ment|ing)|career|data\s+analyst|software\s+engineer|python\s+developer)\b", normalized))
        if (job_site_match or is_job_query) and not re.search(r"\b(log\s+(?:a\s+)?job|log\s+application|i\s+applied|add\s+job|job\s+application\s+summary|job\s+tracker\s+summary)\b", normalized):
            site = job_site_match.group(1) if job_site_match else "linkedin"
            wants_job_report = bool(re.search(r"\b(report|analysis|analyse|analyze|links|list|compare|scrape|extract|find\s+all)\b", normalized))

            # Extract location if specified (e.g. "in coimbatore", "in chennai", "remote", "bangalore")
            loc_match = re.search(r"\b(?:in|at|near|location)\s+([a-zA-Z\s]{2,25}?)(?:\s+(?:on|via|from|for|with|experience|fresher|remote|hybrid|report|analysis|links)|$)", normalized)
            location = loc_match.group(1).strip() if loc_match else ("Remote" if "remote" in normalized else "Coimbatore, Tamil Nadu, India")

            # Clean filler words to extract the role/keywords
            role = re.sub(
                r"\b(need\s+to|i\s+want\s+to|please|can\s+you|open|go\s+to|visit|on|in|at|via|from|the|site|website|app|and|search|for|find|show|me|jobs?|openings?|vacancies|hiring|report|analysis|analyse|analyze|links|list|compare|linkedin(?:\.com)?|naukri(?:\.com)?|indeed(?:\.com)?|glassdoor(?:\.co\.in|\.com)?|internshala(?:\.com)?|wellfound(?:\.com)?)\b",
                " ",
                normalized,
            )
            if loc_match:
                role = role.replace(loc_match.group(1).strip(), " ")
            role = re.sub(r"\s+", " ", role).strip() or "Data Analyst"

            q_role = urllib.parse.quote_plus(role)
            q_loc = urllib.parse.quote_plus(location)

            if site == "naukri":
                slug_role = re.sub(r"[^a-z0-9]+", "-", role.lower()).strip("-")
                slug_loc = re.sub(r"[^a-z0-9]+", "-", location.split(",")[0].lower()).strip("-")
                target_url = f"https://www.naukri.com/{slug_role}-jobs-in-{slug_loc}"
            elif site == "indeed":
                target_url = f"https://in.indeed.com/jobs?q={q_role}&l={q_loc}"
            elif site == "internshala":
                slug_role = re.sub(r"[^a-z0-9]+", "-", role.lower()).strip("-")
                target_url = f"https://internshala.com/internships/{slug_role}-internship/"
            elif site == "glassdoor":
                target_url = f"https://www.glassdoor.co.in/Job/jobs.htm?sc.keyword={q_role}"
            else:
                # LinkedIn public jobs search URL (works even without logging in!)
                f_wt = "&f_WT=2" if "remote" in normalized else ("&f_WT=3" if "hybrid" in normalized else "")
                f_exp = "&f_E=2" if any(k in normalized for k in ("fresher", "entry level", "0-1", "junior")) else ""
                target_url = f"https://www.linkedin.com/jobs/search/?keywords={q_role}&location={q_loc}{f_wt}{f_exp}"

            if wants_job_report or any(k in normalized for k in ("excel", "save", "track", "extract", "scrape", "get", "list")):
                return self.validate({"agent": "desktop_control", "tool": "scrape_jobs", "payload": {"role": role, "location": location, "site": site, "reason": f"Scrape {site.title()} jobs for {role} in {location}."}, "confidence": 0.99, "needs_clarification": False})
            if False:
                return self.validate({
                    "agent": "web_research",
                    "tool": "search_web",
                    "payload": {
                        "query": f"site:linkedin.com/jobs OR site:naukri.com {role} jobs in {location}",
                        "formats": ["md"],
                    },
                    "confidence": 0.99,
                    "needs_clarification": False,
                })

            return self.validate({
                "agent": "browser_control",
                "tool": "open_url",
                "payload": {
                    "url": target_url,
                    "reason": f"Open {site.title()} job search for '{role}' in {location}.",
                },
                "confidence": 0.99,
                "needs_clarification": False,
            })

        site_match = re.search(
            r"\b(amazon|flipkart|youtube|google)\b",
            normalized,
        )
        wants_analysis = bool(re.search(r"\b(report|analysis|analyse|analyze|links|compare|price|lowest|cheapest)\b", normalized))
        if site_match and wants_analysis:
            return self.validate({
                "agent": "web_research",
                "tool": "search_web",
                "payload": {"query": text, "formats": ["md"]},
                "confidence": 0.99,
                "needs_clarification": False,
            })

        if site_match and re.search(
            r"\b(open|search|find|show|buy|shop|look|play|watch)\b",
            normalized,
        ):
            site = site_match.group(1)
            low_price = bool(
                re.search(
                    r"\b(low\s*price|lowest\s*price|cheap|cheapest|budget|low\s*to\s*high|under\s*\d+)\b",
                    normalized,
                )
            )
            high_price = bool(
                re.search(
                    r"\b(high\s*price|highest\s*price|expensive|high\s*to\s*low)\b",
                    normalized,
                )
            )

            query = re.sub(
                r"\b(need\s+to|i\s+want\s+to|please|can\s+you|open|go\s+to|visit|on|in|at|the|site|website|app|and|search|for|find|show|me|with|by|low\s*price|lowest\s*price|cheap|cheapest|budget|low\s*to\s*high|high\s*price|highest\s*price|high\s*to\s*low|amazon(?:\.in|\.com)?|flipkart(?:\.com)?|youtube(?:\.com)?|google(?:\.com)?)\b",
                " ",
                normalized,
            )
            query = re.sub(r"\s+", " ", query).strip()
            encoded = urllib.parse.quote_plus(query)

            if site == "amazon":
                if query:
                    sort_param = (
                        "&s=price-asc-rank"
                        if low_price
                        else ("&s=price-desc-rank" if high_price else "")
                    )
                    target_url = f"https://www.amazon.in/s?k={encoded}{sort_param}"
                else:
                    target_url = "https://amazon.in"
            elif site == "flipkart":
                if query:
                    sort_param = (
                        "&sort=price_asc"
                        if low_price
                        else ("&sort=price_desc" if high_price else "")
                    )
                    target_url = f"https://www.flipkart.com/search?q={encoded}{sort_param}"
                else:
                    target_url = "https://www.flipkart.com/search?q="
            elif site == "youtube":
                target_url = (
                    f"https://www.youtube.com/results?search_query={encoded}"
                    if query
                    else "https://www.youtube.com/results?search_query="
                )
            else:
                target_url = (
                    f"https://www.google.com/search?q={encoded}"
                    if query
                    else "https://www.google.com/search?q="
                )

            return self.validate({
                "agent": "browser_control",
                "tool": "open_url",
                "payload": {
                    "url": target_url,
                    "reason": f"Open {site.title()} and search for '{query or site}'.",
                },
                "confidence": 0.99,
                "needs_clarification": False,
            })

        if re.search(
            r"\b(tnreginet|encumbrance certificate|guideline value|property registration|registration procedure)\b",
            normalized,
        ):
            query = re.sub(
                r"\b(friday[, ]*|explain|tell me about|research|look up)\b",
                "",
                text,
                flags=re.I,
            ).strip()
            return self.validate({
                "agent": "tnreginet",
                "tool": "tnreginet_research",
                "payload": {"query": query or text},
                "confidence": 0.99,
                "needs_clarification": False,
            })

        document_context = re.search(
            r"\b(documents?|pdfs?|docx|spreadsheets?|uploaded file|this file|document library|registration date|property document|missing details|missing information|inconsisten)\b",
            normalized,
        )
        if document_context:
            operation = (
                "compare"
                if re.search(r"\bcompare\b", normalized)
                else "read"
                if re.search(r"\b(read|extract)\b", normalized)
                else "answer"
            )
            return self.validate({
                "agent": "document_analysis",
                "tool": "analyze_document",
                "payload": {"operation": operation, "question": text},
                "confidence": 0.96,
                "needs_clarification": False,
            })

        if re.search(
            r"\b(search|find|look up|browse|research|compare|analyse|analyze|detailed report|prepare a report|தேடு|ஆய்வு|ஒப்பிடு|இணையத்தில்)\b",
            normalized,
        ):
            query = re.sub(
                r"^(search for|search|find|look up|browse|research|prepare a detailed report about|prepare a report about|compare|தேடு|ஆய்வு|ஒப்பிடு|இணையத்தில்)",
                "",
                normalized,
                flags=re.I,
            ).strip()
            return self.validate({
                "agent": "web_research",
                "tool": "search_web",
                "payload": {"query": query},
                "confidence": 0.99,
                "needs_clarification": False,
            })

        if re.search(
            r"^(open|launch|start|திற)\s+(?:the\s+)?(chrome|edge|notepad|calculator|explorer|vscode|code|visual studio code|word|excel|powerpoint|terminal|settings|camera|camara)",
            normalized,
        ):
            app_name = re.sub(
                r"^(open|launch|start|திற)\s+(?:the\s+)?",
                "",
                normalized,
                flags=re.I,
            ).strip()
            if app_name in {"code", "visual studio code"}:
                app_alias = "vscode"
            elif app_name in {"camera", "camara"}:
                app_alias = "camera"
            else:
                app_alias = app_name
            return self.validate({
                "agent": "desktop_control",
                "tool": "open_app",
                "payload": {"app": app_alias},
                "confidence": 0.99,
                "needs_clarification": False,
            })

        if re.search(
            r"^(open|\u0ba4\u0bbf\u0bb1)\s+(?:folder\s+)?(downloads|documents|desktop|pictures|videos)",
            normalized,
        ):
            folder = re.sub(
                r"^(open|\u0ba4\u0bbf\u0bb1)\s+(?:folder\s+)?",
                "",
                normalized,
                flags=re.I,
            ).strip()
            return self.validate({
                "agent": "desktop_control",
                "tool": "open_folder",
                "payload": {"folder": folder},
                "confidence": 0.99,
                "needs_clarification": False,
            })

        if re.search(r"https?://", normalized):
            url_match = re.search(r"https?://[^\s]+", text)
            if url_match:
                return self.validate({
                    "agent": "browser_control",
                    "tool": "open_url",
                    "payload": {"url": url_match.group(0)},
                    "confidence": 0.99,
                    "needs_clarification": False,
                })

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
        try:
            data = json.loads(content)
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}

    def validate(self, raw: Dict) -> Dict:
        if not isinstance(raw, dict):
            return {
                "success": True,
                "needs_clarification": True,
                "agent": None,
                "tool": None,
                "payload": {},
                "confidence": 0.0,
                "message": "Please clarify what you would like FRIDAY to do.",
            }

        agent = str(raw.get("agent") or "").strip()
        tool = str(raw.get("tool") or "").strip()
        payload = raw.get("payload") if isinstance(raw.get("payload"), dict) else {}
        try:
            confidence = float(raw.get("confidence", 0.0))
        except (TypeError, ValueError):
            confidence = 0.0
        needs_clarification = bool(raw.get("needs_clarification", False))

        if (
            agent not in self.VALID_AGENTS
            or tool not in self.AGENT_TOOLS.get(agent, set())
            or confidence < 0.55
            or needs_clarification
        ):
            return {
                "success": True,
                "needs_clarification": True,
                "agent": agent if agent in self.VALID_AGENTS else None,
                "tool": tool or None,
                "payload": payload,
                "confidence": round(confidence, 2),
                "message": str(
                    raw.get("message")
                    or ""
                ),
            }

        return {
            "success": True,
            "needs_clarification": False,
            "agent": agent,
            "tool": tool,
            "payload": payload,
            "confidence": round(confidence, 2),
            "message": str(raw.get("message") or ""),
        }
