"""Configurable public web search providers."""

import html
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Dict, List


class SearchProvider:
    def __init__(self):
        self.provider = os.getenv("SEARCH_PROVIDER", "bing").strip().lower()
        self.tavily_key = os.getenv("TAVILY_API_KEY", "")
        self.searxng_url = os.getenv("SEARXNG_URL", "").strip().rstrip("/")

    def search(self, query: str, max_results: int = 5) -> List[Dict]:
        query = str(query or "").strip()
        if not query:
            raise ValueError("Search query is required.")
        if len(query) > 300:
            raise ValueError("Search query is too long.")

        if self.provider == "tavily" and self.tavily_key:
            return self._tavily(query, max_results)
        if self.provider == "searxng" and self.searxng_url:
            return self._searxng(query, max_results)
        return self._bing(query, max_results)

    def search_multiple(self, queries: List[str], max_results_per_query: int = 5) -> List[Dict]:
        combined = []
        seen = set()
        for query in queries:
            for item in self.search(query, max_results_per_query):
                url = item.get("url", "")
                if url and url not in seen:
                    seen.add(url)
                    combined.append(item)
        return combined

    def _bing(self, query: str, max_results: int) -> List[Dict]:
        rss_url = "https://www.bing.com/search?format=rss&q=" + urllib.parse.quote_plus(query)
        request = urllib.request.Request(rss_url, headers={"User-Agent": "Mozilla/5.0 FridayResearch/1.0"})
        with urllib.request.urlopen(request, timeout=15) as response:
            root = ET.fromstring(response.read())

        results = []
        for item in root.findall("./channel/item"):
            title = html.unescape(re.sub(r"<[^>]+>", "", item.findtext("title") or "")).strip()
            snippet = html.unescape(re.sub(r"<[^>]+>", "", item.findtext("description") or "")).strip()
            url = (item.findtext("link") or "").strip()
            published = (item.findtext("pubDate") or "").strip()
            if title and url:
                results.append({"title": title, "url": url, "description": snippet, "published": published, "source": "Bing"})
            if len(results) >= max_results:
                break
        return results

    def _searxng(self, query: str, max_results: int) -> List[Dict]:
        url = self.searxng_url + "/search?" + urllib.parse.urlencode({"q": query, "format": "json"})
        request = urllib.request.Request(url, headers={"User-Agent": "FridayResearch/1.0"})
        with urllib.request.urlopen(request, timeout=15) as response:
            import json
            data = json.loads(response.read().decode("utf-8"))

        results = []
        for item in data.get("results", []):
            results.append({
                "title": str(item.get("title", "")).strip(),
                "url": str(item.get("url", "")).strip(),
                "description": str(item.get("content", "")).strip(),
                "published": str(item.get("publishedDate") or "").strip(),
                "source": str(item.get("engine", "SearXNG")),
            })
            if len(results) >= max_results:
                break
        return results

    def _tavily(self, query: str, max_results: int) -> List[Dict]:
        import json
        payload = json.dumps({"api_key": self.tavily_key, "query": query, "max_results": max_results}).encode("utf-8")
        request = urllib.request.Request("https://api.tavily.com/search", data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))

        results = []
        for item in data.get("results", []):
            results.append({
                "title": str(item.get("title", "")).strip(),
                "url": str(item.get("url", "")).strip(),
                "description": str(item.get("content", "")).strip(),
                "published": str(item.get("published_date") or "").strip(),
                "source": "Tavily",
            })
        return results
