"""Safe local extraction for common office and text document formats."""

import os
import re
import zipfile
from pathlib import Path


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".csv", ".txt"}


class DocumentReader:
    SUPPORTED_EXTENSIONS = SUPPORTED_EXTENSIONS

    def __init__(self, approved_root, ocr_enabled=True, max_bytes=25 * 1024 * 1024):
        self.root = Path(approved_root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.ocr_enabled = ocr_enabled
        self.max_bytes = int(max_bytes)

    def validate_path(self, path):
        resolved = Path(path).resolve()
        if not resolved.is_relative_to(self.root):
            raise ValueError("Document path is outside the approved document folder.")
        if not resolved.is_file():
            raise FileNotFoundError("Document file not found.")
        if resolved.suffix.lower() not in SUPPORTED_EXTENSIONS:
            raise ValueError("Unsupported document type.")
        if resolved.stat().st_size > self.max_bytes:
            raise ValueError("Document exceeds the configured file-size limit.")
        return resolved

    @staticmethod
    def safe_filename(name):
        name = Path(str(name or "document")).name
        name = re.sub(r"[^\w.() -]", "_", name, flags=re.UNICODE).strip(" .")
        return name[:160] or "document"

    def extract(self, path):
        source = self.validate_path(path)
        suffix = source.suffix.lower()
        self._validate_signature(source)
        if suffix in {".docx", ".xlsx"}:
            self._validate_office_archive(source)
        if suffix == ".pdf":
            pages, errors = self._pdf(source)
        elif suffix == ".docx":
            pages, errors = self._docx(source)
        elif suffix == ".xlsx":
            pages, errors = self._xlsx(source)
        elif suffix == ".csv":
            pages, errors = self._csv(source)
        else:
            pages, errors = self._text(source)
        for page in pages:
            page["headings"] = list(dict.fromkeys(page.get("headings", []) + self._headings(page.get("text", ""))))
        return {
            "filename": source.name,
            "file_type": suffix.lstrip("."),
            "pages": pages,
            "page_count": len(pages),
            "errors": errors,
            "text": "\n\n".join(page.get("text", "") for page in pages),
        }

    @staticmethod
    def _validate_signature(source):
        suffix = source.suffix.lower()
        with source.open("rb") as handle:
            sample = handle.read(4096)
        if suffix == ".pdf" and b"%PDF-" not in sample[:1024]:
            raise ValueError("File content does not match the PDF extension.")
        if suffix in {".docx", ".xlsx"} and not zipfile.is_zipfile(source):
            raise ValueError("File content is not a valid Office document archive.")
        if suffix in {".txt", ".csv"} and b"\x00" in sample:
            raise ValueError("Text/CSV file contains binary data and cannot be safely decoded.")

    @staticmethod
    def _validate_office_archive(source):
        try:
            with zipfile.ZipFile(source) as archive:
                names = set(archive.namelist())
                required = {"[Content_Types].xml", "word/document.xml"} if source.suffix.lower() == ".docx" else {"[Content_Types].xml", "xl/workbook.xml"}
                if not required.issubset(names):
                    raise ValueError("Office archive content does not match its file extension.")
                total = sum(item.file_size for item in archive.infolist())
                if total > 200 * 1024 * 1024:
                    raise ValueError("Office document expands beyond the safe processing limit.")
        except zipfile.BadZipFile as error:
            raise ValueError("Office document is not a valid DOCX/XLSX archive.") from error

    def _pdf(self, source):
        import fitz
        pages, errors = [], []
        with fitz.open(str(source)) as pdf:
            for index, page in enumerate(pdf, start=1):
                try:
                    text = page.get_text("text") or ""
                    tables = []
                    try:
                        tables = [table.extract() for table in page.find_tables().tables]
                    except Exception:
                        pass
                    for table in tables:
                        rendered = "\n".join(" | ".join("" if cell is None else str(cell) for cell in row) for row in table)
                        if rendered.strip():
                            text += "\n\n" + rendered
                    if len(text.strip()) < 80 and self.ocr_enabled:
                        try:
                            import pytesseract
                            from PIL import Image
                            configured_tesseract = os.getenv("TESSERACT_CMD", "").strip()
                            if configured_tesseract:
                                pytesseract.pytesseract.tesseract_cmd = configured_tesseract
                            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                            ocr_text = pytesseract.image_to_string(Image.frombytes("RGB", [pix.width, pix.height], pix.samples))
                            if ocr_text.strip():
                                text = ocr_text
                            else:
                                errors.append({"page": index, "error": "OCR returned no readable text."})
                        except Exception as error:
                            errors.append({"page": index, "error": f"OCR unavailable: {error}"})
                    if not text.strip():
                        errors.append({"page": index, "error": "Page contains no extractable text."})
                    pages.append({"page_number": index, "page_label": str(index), "text": text.strip(), "tables": tables})
                except Exception as error:
                    errors.append({"page": index, "error": str(error)})
                    pages.append({"page_number": index, "page_label": str(index), "text": "", "tables": []})
        return pages, errors

    def _docx(self, source):
        from docx import Document
        doc = Document(str(source))
        parts, tables, headings = [], [], []
        for paragraph in doc.paragraphs:
            text = paragraph.text.strip()
            if text:
                parts.append(text)
                style = getattr(paragraph.style, "name", "") or ""
                if style.lower().startswith(("heading", "title", "subtitle")):
                    headings.append(text)
        for table in doc.tables:
            rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
            tables.append(rows)
            parts.append("\n".join(" | ".join(row) for row in rows))
        # DOCX does not expose rendered page breaks reliably; cite structural section instead.
        text = "\n".join(parts)
        errors = [] if text.strip() else [{"page": None, "error": "Document contains no readable paragraph or table text."}]
        return [{"page_number": None, "page_label": "DOCX (page layout unavailable)", "text": text, "tables": tables, "headings": headings}], errors

    def _xlsx(self, source):
        from openpyxl import load_workbook
        workbook = load_workbook(str(source), read_only=True, data_only=True)
        pages, errors = [], []
        try:
            for sheet in workbook.worksheets:
                rows = []
                for row in sheet.iter_rows(values_only=True):
                    values = ["" if value is None else str(value) for value in row]
                    if any(values):
                        rows.append(values)
                text = "\n".join(" | ".join(row) for row in rows)
                pages.append({"page_number": None, "page_label": f"Sheet: {sheet.title}", "text": text, "tables": rows})
        finally:
            workbook.close()
        return pages, errors

    def _csv(self, source):
        import pandas as pd
        pages, errors = [], []
        for encoding in ("utf-8-sig", "cp1252"):
            try:
                for frame in pd.read_csv(source, header=None, dtype=str, keep_default_na=False, chunksize=60, encoding=encoding, engine="python"):
                    rows = frame.values.tolist()
                    text = "\n".join(" | ".join(row) for row in rows)
                    page_no = len(pages) + 1
                    start_row = len(pages) * 60 + 1
                    end_row = start_row + len(rows) - 1
                    pages.append({"page_number": None, "page_label": f"CSV rows {start_row}-{end_row}", "text": text, "tables": rows})
                break
            except UnicodeDecodeError:
                pages.clear()
                continue
            except pd.errors.EmptyDataError:
                return [], [{"page": None, "error": "CSV file contains no readable rows."}]
            except Exception as error:
                return pages, [{"page": None, "error": f"CSV extraction failed: {error}"}]
        if not pages and not errors:
            errors.append({"page": None, "error": "CSV text could not be decoded."})
        return pages, errors

    def _text(self, source):
        errors, pages = [], []
        try:
            text = source.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = source.read_text(encoding="cp1252")
            except Exception as error:
                return [], [{"page": None, "error": f"Could not decode text file: {error}"}]
        lines = text.splitlines()
        if not text.strip():
            return [{"page_number": 1, "page_label": "1", "text": "", "tables": []}], [{"page": 1, "error": "Text file contains no readable content."}]
        for index in range(0, max(1, len(lines)), 60):
            content = "\n".join(lines[index:index + 60])
            section_no = len(pages) + 1
            pages.append({"page_number": None, "page_label": f"Text section {section_no}", "text": content, "tables": []})
        return pages, errors

    @staticmethod
    def _headings(text):
        headings = []
        for line in (text or "").splitlines():
            value = line.strip()
            if not value or len(value) > 140:
                continue
            if value.startswith("#") or (value.isupper() and len(value) > 2) or re.match(r"^(section|chapter|article|part)\s+[\w.-]+", value, re.I):
                headings.append(value.lstrip("# "))
        return headings[:40]
