"""Internet Research Agent orchestration."""

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List

from app.core.agent_interface import AgentInterface, AgentResult


class InternetResearchAgent(AgentInterface):
    name = "web_research"
    description = "Public internet research, source extraction, analysis, and reports"

    def __init__(self, search_provider, browser, analyzer, reporter, model: str, host: str):
        base = Path(__file__).resolve().parents[2]
        self.search_provider = search_provider
        self.browser = browser
        self.analyzer = analyzer
        self.reporter = reporter
        self.model = model
        self.host = host
        self.session_dir = base / "data" / "research"
        self.status_dir = self.session_dir / "sessions"
        self.status_dir.mkdir(parents=True, exist_ok=True)

    def validate_input(self, payload: Dict) -> str:
        objective = str(payload.get("query") or payload.get("objective") or "").strip()
        if len(objective) < 2:
            return "A research objective is required."
        if len(objective) > 600:
            return "Research objective is too long."
        formats = payload.get("formats", [])
        if isinstance(formats, str):
            formats = [formats]
        for item in formats:
            if str(item).lower().replace(".", "") not in {"pdf", "docx", "txt", "markdown", "md"}:
                return f"Unsupported report format: {item}"
        return ""

    def execute(self, payload: Dict) -> AgentResult:
        error = self.validate_input(payload)
        if error:
            return AgentResult(False, self.name, "", error=error)

        objective = str(payload.get("query") or payload.get("objective", "")).strip()
        language = str(payload.get("language", "auto"))
        screenshot = bool(payload.get("screenshot", False))
        max_pages = max(1, min(int(payload.get("max_pages", 5) or 5), 8))
        formats = payload.get("formats", [])
        if isinstance(formats, str):
            formats = [formats]

        session_id = str(uuid.uuid4())
        status = {
            "id": session_id,
            "objective": objective,
            "status": "starting",
            "selected_agent": "Lucky - Internet Research",
            "queries": [],
            "websites_visited": [],
            "sources_collected": 0,
            "analysis_progress": "not_started",
            "report_status": "not_requested" if not formats else "pending",
            "report_files": [],
            "errors": [],
            "started_at": datetime.now().isoformat(timespec="seconds"),
        }
        self._save_status(status)

        try:
            status["status"] = "generating_queries"
            self._save_status(status)
            queries = self.analyzer.generate_queries(objective, language=language)
            status["queries"] = queries

            status["status"] = "searching"
            self._save_status(status)
            search_results = self.search_provider.search_multiple(queries, max_results_per_query=5)

            status["websites_visited"] = [item["url"] for item in search_results if item.get("url")][:max_pages]
            status["sources_collected"] = len(search_results)
            self._save_status(status)

            status["status"] = "extracting_pages"
            self._save_status(status)
            extracted = self.browser.extract_multiple(status["websites_visited"], screenshot=screenshot, max_pages=max_pages)

            for extracted_item, search_item in zip(extracted, search_results[:len(extracted)]):
                if extracted_item.get("success"):
                    extracted_item.setdefault("title", search_item.get("title", ""))
                    extracted_item.setdefault("published", search_item.get("published", ""))
                    extracted_item.setdefault("description", search_item.get("description", ""))

            usable = [item for item in extracted if item.get("success") and item.get("text")]
            status["sources_collected"] = len(usable) or len(search_results)

            status["status"] = "analysing"
            status["analysis_progress"] = "in_progress"
            self._save_status(status)
            analysis = self.analyzer.analyze(objective, usable or search_results, language=language)
            status["analysis_progress"] = "completed"

            response_parts = []
            if language == "en-IN":
                response_parts.append(analysis.get("executive_summary", "Research completed."))
                response_parts.append("Key findings:")
            elif language == "ta-IN":
                response_parts.append(analysis.get("executive_summary", "ஆய்வு முடிந்தது."))
                response_parts.append("முக்கிய கண்டுபிடிப்புகள்:")
            else:
                response_parts.append(analysis.get("executive_summary", "Research completed."))
                response_parts.append("Key findings:")

            findings = analysis.get("key_findings", [])
            if isinstance(findings, list):
                response_parts.extend([f"- {item}" for item in findings[:6]])

            source_urls = []
            for item in usable or search_results:
                url = item.get("url")
                if url and url not in source_urls:
                    source_urls.append(url)
            all_items = []
            for item in usable:
                for p_item in item.get("items", []):
                    if p_item not in all_items:
                        all_items.append(p_item)
            all_items.sort(key=lambda x: (x.get("price_value") is None, x.get("price_value") or 0.0))

            if all_items:
                response_parts.append("Extracted Product / Page Links (Sorted by Price):")
                for idx, p_item in enumerate(all_items[:10], start=1):
                    price_tag = f" [{p_item['price']}]" if p_item.get("price") else ""
                    response_parts.append(f"{idx}. {p_item['title']}{price_tag} -> {p_item['url']}")

            if source_urls:
                if language == "ta-IN":
                    response_parts.append("ஆதாரங்கள்:")
                else:
                    response_parts.append("Sources:")
                response_parts.extend(source_urls[:8])

            report_result = None
            if not formats and any(k in objective.lower() for k in ("report", "analysis", "analyse", "analyze", "lowest", "price", "compare")):
                formats = ["md"]
            if formats:
                status["status"] = "generating_report"
                status["report_status"] = "generating"
                self._save_status(status)
                report_result = self.reporter.generate(objective, objective, analysis, usable or search_results, formats=formats)
                status["report_status"] = "completed"
                status["report_files"] = list(report_result.get("files", {}).values())

            status["status"] = "completed"
            status["completed_at"] = datetime.now().isoformat(timespec="seconds")
            self._save_status(status)

            data = {
                "session_id": session_id,
                "objective": objective,
                "queries": queries,
                "sources_collected": status["sources_collected"],
                "websites_visited": status["websites_visited"],
                "analysis": analysis,
                "sources": source_urls,
                "extracted_links": all_items[:15],
                "report": report_result,
                "status": status,
            }
            return AgentResult(True, self.name, "\n".join(response_parts), data)
        except Exception as error:
            status["status"] = "failed"
            status["errors"] = [str(error)]
            status["completed_at"] = datetime.now().isoformat(timespec="seconds")
            self._save_status(status)
            return AgentResult(False, self.name, "", {"session_id": session_id, "status": status}, error=str(error))

    def _save_status(self, status: Dict) -> None:
        path = self.status_dir / f"{status['id']}.json"
        path.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")

    def get_status(self, session_id: str = None) -> Dict:
        sessions = sorted(self.status_dir.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
        if session_id:
            path = self.status_dir / f"{session_id}.json"
            if not path.exists():
                raise KeyError("Research session not found.")
            sessions = [path]
        if not sessions:
            return {"active": None, "sessions": []}
        records = []
        for path in sessions[:20]:
            try:
                records.append(json.loads(path.read_text(encoding="utf-8")))
            except Exception:
                pass
        return {"active": records[0] if records else None, "sessions": records}
