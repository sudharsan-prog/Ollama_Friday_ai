"""Research query generation and evidence analysis using Ollama with local fallback."""

import re
import ollama


class ResearchAnalyzer:
    def __init__(self, model: str, host: str):
        self.model = model
        self.host = host

    def generate_queries(self, objective: str, language: str = "auto", max_queries: int = 4):
        objective = str(objective or "").strip()
        if not objective:
            raise ValueError("Research objective is required.")

        prompt = f"""Generate up to {max_queries} concise public-web search queries for this research objective.
Return only a JSON array of strings.
Do not include site restrictions, private systems, or illegal sources.
Language context: {language}
Objective: {objective}
"""
        try:
            response = ollama.Client(host=self.host).chat(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                think=False,
                stream=False,
                options={"temperature": 0.15, "num_ctx": 2048, "num_predict": 180, "top_p": 0.85},
            )
            import json
            content = re.sub(r"^```(?:json)?", "", response["message"]["content"].strip(), flags=re.I).strip()
            content = re.sub(r"```$", "", content).strip()
            queries = json.loads(content)
            if isinstance(queries, list):
                clean = []
                for item in queries:
                    item = str(item).strip()
                    if item and item not in clean:
                        clean.append(item)
                    if len(clean) >= max_queries:
                        break
                if clean:
                    return clean
        except Exception:
            pass

        return [objective, f"{objective} latest sources", f"{objective} official information"][:max_queries]

    def analyze(self, objective: str, sources: list, language: str = "auto"):
        if not sources:
            return {
                "executive_summary": "No usable public sources were collected.",
                "objective": objective,
                "key_findings": ["No verified findings because search or page extraction failed."],
                "detailed_analysis": "No evidence was available to analyse.",
                "source_comparison": "No sources could be compared.",
                "conflicts": ["No source conflicts could be determined."],
                "risks": ["Search provider or network failure", "Evidence is incomplete"],
                "conclusion": "Research could not be completed with verified sources.",
            }

        evidence = "\n".join(
            f"Source {index}: {item.get('title','')}\nURL: {item.get('url','')}\nPublished: {item.get('published','') or 'Not available'}\nContent: {item.get('text') or item.get('description','')[:3000]}"
            for index, item in enumerate(sources, start=1)
            if item.get("success", True)
        )[:18000]

        language_rule = "Write in clear natural English."
        if language == "ta-IN":
            language_rule = "Write only in natural correctly spaced Tamil Unicode."
        elif language == "tanglish":
            language_rule = "Write in natural Tanglish with useful English terms."

        prompt = f"""You are FRIDAY's Internet Research Analyst.
Use only supplied evidence. Never fabricate citations or facts.
Distinguish verified facts, assumptions, and conflicts.
Identify outdated or missing information.
{language_rule}
Return valid JSON with exactly these keys:
executive_summary, key_findings, detailed_analysis, source_comparison, conflicts, risks, conclusion.
key_findings/conflicts/risks must be arrays of strings.

Research objective:
{objective}

Evidence:
{evidence}
"""
        try:
            response = ollama.Client(host=self.host).chat(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                think=False,
                stream=False,
                options={"temperature": 0.2, "num_ctx": 4096, "num_predict": 700, "top_p": 0.85},
            )
            content = re.sub(r"^```(?:json)?", "", response["message"]["content"].strip(), flags=re.I).strip()
            content = re.sub(r"```$", "", content).strip()
            import json
            start = content.find("{")
            end = content.rfind("}")
            if start >= 0 and end >= start:
                content = content[start:end + 1]
            parsed = json.loads(content)
            if isinstance(parsed, dict):
                return {"objective": objective, **parsed}
        except Exception:
            pass

        titles = [item.get("title", "") for item in sources if item.get("title")][:8]
        return {
            "objective": objective,
            "executive_summary": "Multiple public sources were collected and require review for current accuracy.",
            "key_findings": [title for title in titles if title],
            "detailed_analysis": "Source analysis could not be generated by the local model; the collected evidence is listed in references.",
            "source_comparison": "The evidence came from multiple independent public pages, with no automated confidence comparison available.",
            "conflicts": ["No automated conflict detection result was available."],
            "risks": ["Automated analysis fallback used", "Publication dates and page currency may not be complete"],
            "conclusion": "Additional manual source review is recommended.",
        }
