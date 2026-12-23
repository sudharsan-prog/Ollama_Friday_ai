"""Lucky: dedicated browser/search sub-agent.

Lucky owns web search, Chrome opening, source collection, and concise answer generation.
It never executes arbitrary commands or code.
"""

import os
import re

import ollama


class LuckyAgent:
    def __init__(self, browser_tool, model="qwen3:8b", host="http://127.0.0.1:11434"):
        self.browser = browser_tool
        self.model = model
        self.host = host
        self.name = "Lucky"

    def search(self, query: str, language="auto"):
        query = re.sub(r"^(search|find|look up|browse|தேடு|இணையத்தில்)\s*", "", query, flags=re.I).strip()
        query = re.sub(r"\b(on the web|on browser|online|in browser)\b", "", query, flags=re.I).strip()
        if not query:
            raise ValueError("Search query is empty.")

        results = self.browser.search(query, open_browser=True, max_results=5)
        if not results:
            if language == "en-IN":
                return f"I searched for {query}, but no clear search results were available."
            return f"{query} என்ற விடயத்தைத் தேடினேன், ஆனால் தெளிவான முடிவுகள் கிடைக்கவில்லை."

        evidence = "\n".join(
            f"- {item['title']}: {item['snippet']} ({item['url']})"
            for item in results
            if item.get("title")
        )

        if language == "en-IN":
            language_rule = "Answer only in clear natural English. Use 2-4 short sentences."
        elif language == "ta-IN":
            language_rule = "Answer only in natural, correctly spaced Tamil Unicode. Use 2-4 short sentences."
        elif language == "tanglish":
            language_rule = "Answer in natural Tanglish with useful English terms, but avoid unnatural Roman-script Tamil."
        else:
            language_rule = "Answer in the same language as the search query."

        prompt = f"""You are Lucky, Friday's browser sub-agent.
Use only the supplied search evidence.
Do not invent facts or claim that you opened or checked a page beyond the evidence.
{language_rule}
End with a short source line containing only the most useful URL.

Search query:
{query}

Search evidence:
{evidence}
"""

        try:
            response = ollama.Client(host=self.host).chat(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                think=False,
                stream=False,
                options={"temperature": 0.2, "num_ctx": 2048, "num_predict": 180, "top_p": 0.85},
            )
            answer = response["message"]["content"].strip()
            if answer:
                return answer
        except Exception:
            pass

        first = results[0]
        if language == "en-IN":
            return f"{first['title']}. {first['snippet']} Source: {first['url']}"
        return f"{first['title']} — {first['snippet']}\nஆதாரம்: {first['url']}"
