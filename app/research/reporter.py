"""Research report generation for Markdown, TXT, DOCX, and PDF."""

import re
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List


class ReportGenerator:
    def __init__(self, output_dir: Path = None):
        base = Path(__file__).resolve().parents[2]
        self.output_dir = output_dir or (base / "data" / "reports")
        self.output_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def safe_name(title: str) -> str:
        name = re.sub(r"[^A-Za-z0-9가-힣\u0B80-\u0BFF]+", "-", str(title).strip()).strip("-")
        return (name or "friday-research")[:80]

    def generate(self, title: str, objective: str, analysis: Dict, sources: Iterable[Dict], formats: Iterable[str] = ("markdown",)) -> Dict:
        formats = {str(item).lower().replace(".", "") for item in formats}
        if not formats:
            formats = {"markdown"}
        valid_formats = {"pdf", "docx", "txt", "markdown", "md"}
        formats = formats & valid_formats
        if not formats:
            raise ValueError("No supported report format was requested.")

        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        stem = f"{self.safe_name(title)}-{timestamp}"

        source_list = []
        for index, source in enumerate(sources, start=1):
            if source.get("url"):
                source_list.append({
                    "index": index,
                    "title": source.get("title") or f"Source {index}",
                    "url": source.get("url", ""),
                    "published": source.get("published") or "Not available",
                })

        files = {}
        if formats & {"markdown", "md"}:
            files["markdown"] = self._markdown(self.output_dir / f"{stem}.md", title, objective, analysis, source_list)
        if "txt" in formats:
            files["txt"] = self._text(self.output_dir / f"{stem}.txt", title, objective, analysis, source_list)
        if "docx" in formats:
            files["docx"] = self._docx(self.output_dir / f"{stem}.docx", title, objective, analysis, source_list)
        if "pdf" in formats:
            files["pdf"] = self._pdf(self.output_dir / f"{stem}.pdf", title, objective, analysis, source_list)

        return {"title": title, "output_directory": str(self.output_dir), "files": files}

    @staticmethod
    def _list_text(values):
        values = values if isinstance(values, list) else []
        return "\n".join(f"- {value}" for value in values)

    def _content_sections(self, title, objective, analysis, source_list):
        sections = [
            ("Research Title", title),
            ("Executive Summary", analysis.get("executive_summary", "")),
            ("Research Objective", objective),
            ("Key Findings", self._list_text(analysis.get("key_findings", []))),
            ("Detailed Analysis", analysis.get("detailed_analysis", "")),
            ("Source Comparison", analysis.get("source_comparison", "")),
            ("Risks and Limitations", self._list_text(analysis.get("risks", []))),
            ("Conclusion", analysis.get("conclusion", "")),
        ]
        references = "\n".join(f"- {item['title']} — {item['url']} (Published: {item['published']})" for item in source_list)
        return sections, references

    def _markdown(self, path: Path, title: str, objective: str, analysis: Dict, source_list: List[Dict]):
        sections, references = self._content_sections(title, objective, analysis, source_list)
        lines = [f"# {title}", ""]
        for heading, content in sections:
            lines.extend([f"## {heading}", str(content).strip(), ""])
        lines.extend(["## References", references or "No sources were collected.", ""])
        path.write_text("\n".join(lines), encoding="utf-8")
        return str(path)

    def _text(self, path: Path, title: str, objective: str, analysis: Dict, source_list: List[Dict]):
        sections, references = self._content_sections(title, objective, analysis, source_list)
        lines = [title, "=" * len(title), ""]
        for heading, content in sections:
            lines.extend([heading, "-" * len(heading), str(content).strip(), ""])
        lines.extend(["References", "----------", references or "No sources were collected.", ""])
        path.write_text("\n".join(lines), encoding="utf-8")
        return str(path)

    def _docx(self, path: Path, title: str, objective: str, analysis: Dict, source_list: List[Dict]):
        from docx import Document

        document = Document()
        document.add_heading(title, level=0)
        sections, references = self._content_sections(title, objective, analysis, source_list)
        for heading, content in sections:
            document.add_heading(heading, level=1)
            if heading in {"Key Findings", "Risks and Limitations"}:
                for line in str(content).splitlines():
                    if line.startswith("- "):
                        document.add_paragraph(line[2:], style="List Bullet")
            else:
                document.add_paragraph(str(content).strip())

        document.add_heading("References", level=1)
        if source_list:
            for item in source_list:
                paragraph = document.add_paragraph(style="List Number")
                paragraph.add_run(f"{item['title']} — ")
                paragraph.add_run(item["url"])
                paragraph.add_run(f" (Published: {item['published']})")
        else:
            document.add_paragraph("No sources were collected.")
        document.save(str(path))
        return str(path)

    def _pdf(self, path: Path, title: str, objective: str, analysis: Dict, source_list: List[Dict]):
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

        document = SimpleDocTemplate(str(path), pagesize=A4)
        styles = getSampleStyleSheet()
        flow = [Paragraph(title, styles["Title"]), Spacer(1, 12)]
        sections, references = self._content_sections(title, objective, analysis, source_list)
        for heading, content in sections:
            flow.append(Paragraph(heading, styles["Heading1"]))
            for line in str(content).split("\n"):
                if line.strip():
                    flow.append(Paragraph(line.strip(), styles["BodyText"]))
            flow.append(Spacer(1, 6))

        flow.append(Paragraph("References", styles["Heading1"]))
        if source_list:
            for item in source_list:
                flow.append(Paragraph(f"{item['title']} — {item['url']} (Published: {item['published']})", styles["BodyText"]))
        else:
            flow.append(Paragraph("No sources were collected.", styles["BodyText"]))

        document.build(flow)
        return str(path)
