import csv
import hashlib
import io

import pytest
from docx import Document
from openpyxl import Workbook

from app.documents.reader import DocumentReader
from app.documents.knowledge_base import DocumentKnowledgeBase
from app.documents.analyzer import DocumentAnalyzer
from app.documents.agent import DocumentAnalysisAgent
from app.documents.service import DocumentLibrary
from app.agents.tnreginet_agent import TNREGINETAgent
from app.core.agent_router import AgentRouter


@pytest.fixture
def reader(tmp_path):
    return DocumentReader(tmp_path, ocr_enabled=False)


def test_text_extraction_page_numbers_and_headings(tmp_path, reader):
    path = tmp_path / "sample.txt"
    path.write_text("TITLE\n\nRegistration date: 2020-03-14\n" + ("A paragraph.\n" * 70), encoding="utf-8")
    data = reader.extract(path)
    assert data["page_count"] == 2
    assert data["pages"][0]["page_number"] is None
    assert data["pages"][0]["page_label"] == "Text section 1"
    assert "TITLE" in data["pages"][0]["headings"]
    assert "2020-03-14" in data["text"]


def test_docx_extraction(tmp_path, reader):
    doc = Document()
    doc.add_heading("Property Record", level=1)
    doc.add_paragraph("Owner: Example Name")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Date"
    table.cell(0, 1).text = "2022-01-03"
    path = tmp_path / "sample.docx"
    doc.save(path)
    data = reader.extract(path)
    assert "Example Name" in data["text"]
    assert data["pages"][0]["page_number"] is None
    assert data["pages"][0]["tables"]


def test_xlsx_and_csv_extraction(tmp_path, reader):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Transactions"
    sheet.append(["Name", "Date"])
    sheet.append(["A", "2024-05-01"])
    xlsx = tmp_path / "rows.xlsx"
    workbook.save(xlsx)
    assert "2024-05-01" in reader.extract(xlsx)["text"]
    csv_path = tmp_path / "rows.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows([["Name", "Date"], ["B", "2023-02-02"]])
    assert "2023-02-02" in reader.extract(csv_path)["text"]


def test_pdf_multpage_and_ocr_fallback(tmp_path):
    fitz = pytest.importorskip("fitz")
    root = tmp_path / "docs"
    root.mkdir()
    pdf = fitz.open()
    for _ in range(2):
        page = pdf.new_page()
        page.insert_text((72, 72), "A readable sample page for extraction.")
    path = root / "sample.pdf"
    pdf.save(path)
    result = DocumentReader(root, ocr_enabled=False).extract(path)
    assert result["page_count"] == 2
    assert [page["page_number"] for page in result["pages"]] == [1, 2]


def test_scanned_pdf_uses_ocr(tmp_path, monkeypatch):
    fitz = pytest.importorskip("fitz")
    root = tmp_path / "scanned"
    root.mkdir()
    pdf = fitz.open()
    pdf.new_page()
    path = root / "scan.pdf"
    pdf.save(path)
    import pytesseract
    monkeypatch.setattr(pytesseract, "image_to_string", lambda _image: "Registration date: 2021-07-12")
    result = DocumentReader(root, ocr_enabled=True).extract(path)
    assert result["pages"][0]["page_number"] == 1
    assert "2021-07-12" in result["pages"][0]["text"]


def test_docx_heading_is_preserved(tmp_path, reader):
    doc = Document()
    doc.add_heading("Encumbrance Certificate", level=1)
    path = tmp_path / "heading.docx"
    doc.save(path)
    assert "Encumbrance Certificate" in reader.extract(path)["pages"][0]["headings"]


def test_knowledge_base_chunking_and_persistence(tmp_path):
    kb = DocumentKnowledgeBase(tmp_path / "kb", embedder=lambda texts: [[float(len(text)), 1.0] for text in texts])
    chunks = kb._chunks([{"page_number": 4, "page_label": "4", "text": "A" * 2400}])
    assert len(chunks) >= 2
    assert all(item[1]["page_number"] == 4 for item in chunks)
    assert kb.status()["chunks"] == 0


def _local_vector(texts):
    vectors = []
    for text in texts:
        vector = [0.0] * 64
        for token in str(text).lower().split():
            slot = int(hashlib.sha256(token.encode()).hexdigest()[:8], 16) % len(vector)
            vector[slot] += 1.0
        vectors.append(vector)
    return vectors


def test_rag_retrieval_citations_and_persistence(tmp_path):
    pytest.importorskip("chromadb")
    root = tmp_path / "persisted-kb"
    kb = DocumentKnowledgeBase(root, embedder=_local_vector)
    kb.index("property-1", "sale-deed.txt", [
        {"page_number": 1, "page_label": "1", "text": "Buyer name: Arun Kumar."},
        {"page_number": 2, "page_label": "2", "text": "Registration date: 2022-08-19 at Chennai office."},
    ])
    reopened = DocumentKnowledgeBase(root, embedder=_local_vector)
    hits = reopened.search("registration date", document_ids=["property-1"], limit=2)
    assert hits
    assert hits[0]["filename"] == "sale-deed.txt"
    assert hits[0]["page_number"] == 2
    assert "2022-08-19" in hits[0]["text"]


def test_reindex_replaces_previous_chunks(tmp_path):
    pytest.importorskip("chromadb")
    kb = DocumentKnowledgeBase(tmp_path / "replace-kb", embedder=_local_vector)
    kb.index("same-id", "record.txt", [{"page_number": 1, "page_label": "Text section 1", "text": "Old transaction reference."}])
    kb.index("same-id", "record.txt", [{"page_number": 1, "page_label": "Text section 1", "text": "New registration transaction reference."}])
    hits = kb.search("new registration transaction")
    assert len(hits) == 1
    assert "New registration" in hits[0]["text"]


def test_missing_information_is_explicit_without_model_call():
    class EmptyKB:
        def search(self, *_args, **_kwargs):
            return []
    answer = DocumentAnalyzer("unused", "unused", EmptyKB()).answer("What is the survey number?")
    assert "could not find" in answer["answer"].lower()
    assert answer["sources"] == []


def test_document_answer_returns_exact_page_source(monkeypatch):
    class KB:
        def search(self, *_args, **_kwargs):
            return [{"filename": "deed.pdf", "page_number": 7, "page_label": "7", "text": "Registration date: 2020-04-03", "distance": 0.1}]
    class FakeClient:
        def __init__(self, **_kwargs): pass
        def chat(self, **_kwargs):
            return {"message": {"content": '{"answer":"The date is 2020-04-03.","interpretation":"The document states this date."}'}}
    monkeypatch.setattr("ollama.Client", FakeClient)
    answer = DocumentAnalyzer("local", "localhost", KB()).answer("What is the date?")
    assert answer["sources"][0]["filename"] == "deed.pdf"
    assert answer["sources"][0]["page_number"] == 7
    assert answer["sources"][0]["text"] == "Registration date: 2020-04-03"


def test_document_comparison_uses_two_documents(monkeypatch):
    class Library:
        def preview(self, doc_id):
            return {"filename": f"{doc_id}.txt", "text": f"Owner {doc_id}", "pages": []}
    class Analyzer:
        pass
    class FakeClient:
        def __init__(self, **_kwargs): pass
        def chat(self, **_kwargs):
            return {"message": {"content": "The two owner names differ."}}
    monkeypatch.setattr("ollama.Client", FakeClient)
    agent = DocumentAnalysisAgent(Library(), Analyzer(), "local", "localhost")
    result = agent.execute({"operation": "compare", "document_ids": ["first", "second"]})
    assert result.success
    assert "differ" in result.response
    assert result.data["documents"] == ["first.txt", "second.txt"]


def test_library_requires_confirmation_and_blocks_traversal(tmp_path):
    root = tmp_path / "docs"
    reader = DocumentReader(root / "files")
    kb = DocumentKnowledgeBase(root / "index", embedder=_local_vector)
    library = DocumentLibrary(root, reader, kb)
    with pytest.raises(PermissionError):
        library.index("not-present", confirmed=False)
    with pytest.raises(ValueError):
        reader.validate_path(root.parent / "outside.txt")


def test_document_router_and_phase2_comparison_precedence():
    router = AgentRouter(model="unused", host="localhost")
    document = router.classify("Compare these two PDFs")
    internet = router.classify("Compare the latest automotive industry trends")
    assert document["agent"] == "document_analysis"
    assert document["payload"]["operation"] == "compare"
    assert internet["agent"] == "web_research"


def test_remote_document_model_requires_explicit_opt_in(tmp_path):
    kb = DocumentKnowledgeBase(tmp_path / "remote", host="https://model.example", embedder=_local_vector)
    with pytest.raises(PermissionError):
        kb.ensure_local_model()
    allowed = DocumentKnowledgeBase(tmp_path / "remote-allowed", host="https://model.example", embedder=_local_vector, allow_remote=True)
    allowed.ensure_local_model()


def test_tnreginet_public_source_is_official_and_access_dated():
    class Search:
        def search(self, *_args, **_kwargs):
            return [
                {"title": "Official", "url": "https://tnreginet.gov.in/portal/", "description": "Public portal"},
                {"title": "Spoof", "url": "https://tnreginet.gov.in.example.org/", "description": "Not official"},
            ]
    class Browser:
        def extract(self, url):
            return {"success": True, "url": url, "text": "Public registration information"}
    class Analyzer:
        def analyze(self, _query, sources):
            assert len(sources) == 1
            return {"executive_summary": "Public procedure overview.", "detailed_analysis": "The source describes public information."}
    result = TNREGINETAgent(Search(), Browser(), Analyzer()).execute({"query": "registration procedure"})
    assert result.success
    assert len(result.data["sources"]) == 1
    assert result.data["sources"][0]["url"].startswith("https://tnreginet.gov.in/")
    assert result.data["access_date"]
    assert "not legal advice" in result.response.lower()


def test_upload_and_preview_routes_are_local(tmp_path, monkeypatch):
    from app import web
    root = tmp_path / "route-documents"
    reader = DocumentReader(root / "files")
    library = DocumentLibrary(root, reader, DocumentKnowledgeBase(root / "index", embedder=_local_vector))
    monkeypatch.setattr(web, "document_library", library)
    client = web.app.test_client()
    response = client.post("/api/documents/upload", data={"file": (io.BytesIO(b"Registration date: 2024-01-02"), "upload.txt")}, content_type="multipart/form-data")
    assert response.status_code == 201, response.json
    document_id = response.json["document"]["id"]
    preview = client.get(f"/api/documents/{document_id}/preview")
    assert preview.status_code == 200
    assert "2024-01-02" in preview.json["document"]["text"]
