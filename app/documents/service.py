"""Document library catalog and file lifecycle."""

import json
import uuid
from pathlib import Path


class DocumentLibrary:
    def __init__(self, root, reader, knowledge_base):
        self.root = Path(root).resolve()
        self.files_dir = self.root / "files"
        self.files_dir.mkdir(parents=True, exist_ok=True)
        self.catalog_path = self.root / "library.json"
        self.reader = reader
        self.knowledge_base = knowledge_base
        self.documents = self._load()

    def _load(self):
        try:
            value = json.loads(self.catalog_path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self):
        temporary = self.catalog_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.documents, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.catalog_path)

    def add(self, uploaded_file):
        filename = self.reader.safe_filename(uploaded_file.filename)
        if Path(filename).suffix.lower() not in self.reader.SUPPORTED_EXTENSIONS:
            raise ValueError("Only PDF, DOCX, XLSX, CSV, and TXT files are supported.")
        document_id = uuid.uuid4().hex
        target = self.files_dir / f"{document_id}_{filename}"
        uploaded_file.save(target)
        try:
            self.reader.validate_path(target)
            extracted = self.reader.extract(target)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        record = {
            "id": document_id, "filename": filename, "stored_name": target.name,
            "file_type": extracted["file_type"], "status": "processed",
            "page_count": extracted["page_count"], "errors": extracted["errors"],
            "indexed": False, "added_at": __import__("datetime").datetime.now().astimezone().isoformat(),
        }
        self.documents[document_id] = record
        self._save()
        return record

    def list(self):
        return sorted(self.documents.values(), key=lambda item: item.get("added_at", ""), reverse=True)

    def get_path(self, document_id):
        record = self.documents.get(str(document_id))
        if not record:
            raise KeyError("Document not found.")
        return self.reader.validate_path(self.files_dir / record["stored_name"])

    def preview(self, document_id):
        return self.reader.extract(self.get_path(document_id))

    def index(self, document_id, confirmed=False):
        if not confirmed:
            raise PermissionError("Explicit confirmation is required before indexing a document.")
        record = self.documents.get(str(document_id))
        if not record:
            raise KeyError("Document not found.")
        extracted = self.preview(document_id)
        result = self.knowledge_base.index(document_id, record["filename"], extracted["pages"])
        record["indexed"] = True
        record["chunks"] = result["chunks"]
        self._save()
        return result

    def replace(self, document_id, uploaded_file, confirmed=False):
        if not confirmed:
            raise PermissionError("Explicit confirmation is required before replacing a library document.")
        record = self.documents.get(str(document_id))
        if not record:
            raise KeyError("Document not found.")
        filename = self.reader.safe_filename(uploaded_file.filename)
        suffix = Path(filename).suffix.lower()
        if suffix not in self.reader.SUPPORTED_EXTENSIONS:
            raise ValueError("Only PDF, DOCX, XLSX, CSV, and TXT files are supported.")
        candidate = self.files_dir / f"{document_id}_replacement{suffix}"
        uploaded_file.save(candidate)
        try:
            extracted = self.reader.extract(candidate)
            old_path = self.get_path(document_id)
            if record.get("indexed"):
                self.knowledge_base.remove(document_id)
            record.update({
                "filename": filename, "stored_name": candidate.name,
                "file_type": extracted["file_type"], "status": "processed",
                "page_count": extracted["page_count"], "errors": extracted["errors"],
                "indexed": False, "chunks": 0,
                "updated_at": __import__("datetime").datetime.now().astimezone().isoformat(),
            })
            self._save()
            if old_path != candidate:
                old_path.unlink(missing_ok=True)
            return record
        except Exception:
            candidate.unlink(missing_ok=True)
            raise

    def remove(self, document_id, confirmed=False):
        if not confirmed:
            raise PermissionError("Explicit confirmation is required before deleting an indexed document.")
        record = self.documents.get(str(document_id))
        if not record:
            raise KeyError("Document not found.")
        self.knowledge_base.remove(document_id)
        path = self.get_path(document_id)
        path.unlink(missing_ok=True)
        del self.documents[str(document_id)]
        self._save()
        return record
