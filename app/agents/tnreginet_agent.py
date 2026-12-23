"""Public-information helper for TNREGINET; never performs transactions."""

from datetime import date
from urllib.parse import urlparse

from app.core.agent_interface import AgentInterface, AgentResult


class TNREGINETAgent(AgentInterface):
    name = "tnreginet"
    description = "Public TNREGINET information and property-document explanations"

    def __init__(self, search_provider=None, browser=None, analyzer=None):
        self.search_provider = search_provider
        self.browser = browser
        self.analyzer = analyzer

    def execute(self, payload):
        error = self.validate_input(payload)
        if error:
            return AgentResult(False, self.name, "", error=error)
        query = str(payload.get("query") or payload.get("message") or "").strip()
        if not query:
            return AgentResult(False, self.name, "", error="A TNREGINET or property-information question is required.")
        try:
            results = self.search_provider.search(f"site:tnreginet.gov.in {query}", max_results=8) if self.search_provider else []
            official = [item for item in results if self._official_url(item.get("url", ""))]
            pages = []
            if self.browser:
                for item in official[:4]:
                    page = self.browser.extract(item["url"])
                    if page.get("success") and not page.get("captcha_detected") and self._official_url(page.get("url", "")):
                        pages.append({**item, "url": page["url"], "text": page.get("text", "")[:5000]})
            response = self._answer(query, pages or official)
            sources = [{"title": item.get("title", "TNREGINET"), "url": item.get("url"), "accessed": date.today().isoformat()} for item in (pages or official)]
            return AgentResult(True, self.name, response, data={"sources": sources, "access_date": date.today().isoformat(), "official_portal": "https://tnreginet.gov.in/"})
        except Exception as error:
            return AgentResult(False, self.name, "I could not retrieve public TNREGINET information. Please consult the official portal directly.", error=str(error))

    @staticmethod
    def _official_url(url):
        try:
            host = (urlparse(str(url)).hostname or "").lower().rstrip(".")
            return host == "tnreginet.gov.in" or host.endswith(".tnreginet.gov.in")
        except Exception:
            return False

    def _answer(self, query, sources):
        if self.analyzer and sources:
            analysis = self.analyzer.analyze(query, sources)
            answer = analysis.get("executive_summary", "") + "\n\n" + analysis.get("detailed_analysis", "")
            limitations = "\n\nThis is general information, not legal advice. It does not verify ownership or title. No government application or transaction was submitted."
            return answer.strip() + limitations
        if sources:
            excerpts = []
            for item in sources[:5]:
                text = str(item.get("text") or item.get("description") or "").strip()
                if text:
                    excerpts.append(f"{item.get('title') or 'Official source'}: {text[:1200]}")
            evidence = "\n\n".join(excerpts) or "Official search results were found, but no readable page text was available."
            answer = f"Public information retrieved for: {query}\n\n{evidence}"
        else:
            answer = "I could not find matching information in the retrieved public results. Check the official portal at https://tnreginet.gov.in/."
        return answer + "\n\nThis is general information, not legal advice. It does not verify ownership or title. No government application or transaction was submitted."
