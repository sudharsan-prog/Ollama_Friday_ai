"""Persistent local ChromaDB index with Ollama-only embeddings by default."""

import hashlib
import ipaddress
import json
import re
import uuid
from pathlib import Path
from urllib.parse import urlparse


class DocumentKnowledgeBase:
    def __init__(self, root, model="nomic-embed-text", host="http://127.0.0.1:11434", embedder=None, allow_remote=False):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.model = model
        self.host = host
        self.embedder = embedder
        self.allow_remote = bool(allow_remote)
        self.catalog_path = self.root / "catalog.json"
        self._catalog = self._load_catalog()
        self._collection = None

    def _load_catalog(self):
        try:
            data = json.loads(self.catalog_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_catalog(self):
        temp = self.catalog_path.with_suffix(".tmp")
        temp.write_text(json.dumps(self._catalog, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(self.catalog_path)

    def _get_collection(self):
        if self._collection is None:
            import chromadb
            from chromadb.config import Settings
            client = chromadb.PersistentClient(
                path=str(self.root / "chroma"),
                settings=Settings(anonymized_telemetry=False),
            )
            self._collection = client.get_or_create_collection("friday_documents", metadata={"hnsw:space": "cosine"})
        return self._collection

    def _embed(self, texts):
        if self.embedder:
            return self.embedder(texts)
        self.ensure_local_model()
        import ollama
        response = ollama.Client(host=self.host).embed(model=self.model, input=texts)
        return response["embeddings"]

    def ensure_local_model(self):
        parsed = urlparse(self.host if "://" in self.host else "http://" + self.host)
        hostname = (parsed.hostname or "").lower()
        local = hostname == "localhost"
        try:
            local = local or ipaddress.ip_address(hostname).is_loopback
        except ValueError:
            pass
        if not local and not self.allow_remote:
            raise PermissionError("Document content is restricted to local Ollama. Set DOCUMENT_ALLOW_REMOTE_MODEL=true only if you explicitly authorize a remote model host.")

    @staticmethod
    def _chunks(pages, max_chars=1100, overlap=140):
        output = []
        for page in pages:
            text = page.get("text", "")
            if not text.strip():
                continue
            # Split at paragraph/sentence boundaries first, then cap long sections.
            paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
            if not paragraphs:
                paragraphs = [text]
            buffer = ""
            for paragraph in paragraphs:
                while len(paragraph) > max_chars:
                    head, paragraph = paragraph[:max_chars], paragraph[max_chars - overlap:]
                    if buffer:
                        output.append((buffer, page))
                        buffer = ""
                    output.append((head, page))
                if buffer and len(buffer) + len(paragraph) + 2 > max_chars:
                    output.append((buffer, page))
                    buffer = buffer[-overlap:] + "\n" + paragraph
                else:
                    buffer = (buffer + "\n\n" + paragraph).strip()
            if buffer:
                output.append((buffer, page))
        return output

    def index(self, document_id, filename, pages):
        chunks = self._chunks(pages)
        if not chunks:
            raise ValueError("No readable text is available to index.")
        collection = self._get_collection()
        old_ids = collection.get(where={"document_id": str(document_id)}, include=["metadatas"])["ids"]
        version = uuid.uuid4().hex
        new_ids = []
        try:
            for start in range(0, len(chunks), 32):
                batch = chunks[start:start + 32]
                embeddings = self._embed([text for text, _ in batch])
                ids, metadatas, documents = [], [], []
                for offset, (text, page) in enumerate(batch):
                    index = start + offset
                    ids.append(hashlib.sha256(f"{document_id}:{version}:{index}".encode()).hexdigest())
                    documents.append(text)
                    metadatas.append({
                        "document_id": str(document_id),
                        "filename": str(filename),
                        "page_number": int(page["page_number"]) if page.get("page_number") is not None else -1,
                        "page_label": str(page.get("page_label", "Unknown")),
                        "chunk_index": index,
                        "index_version": version,
                    })
                collection.add(ids=ids, documents=documents, metadatas=metadatas, embeddings=embeddings)
                new_ids.extend(ids)
        except Exception:
            if new_ids:
                collection.delete(ids=new_ids)
            raise
        if old_ids:
            collection.delete(ids=old_ids)
        self._catalog[str(document_id)] = {"filename": filename, "chunks": len(chunks), "indexed": True}
        self._save_catalog()
        return {"document_id": str(document_id), "chunks": len(chunks)}

    def search(self, query, document_ids=None, limit=5):
        query = str(query or "").strip()
        if not query:
            return []
        collection = self._get_collection()
        if collection.count() == 0:
            return []
        kwargs = {"query_embeddings": self._embed([query]), "n_results": min(max(int(limit), 1), 12), "include": ["documents", "metadatas", "distances"]}
        if document_ids:
            kwargs["where"] = {"document_id": {"$in": [str(item) for item in document_ids]}}
        result = collection.query(**kwargs)
        hits = []
        for doc, metadata, distance in zip(result["documents"][0], result["metadatas"][0], result["distances"][0]):
            hits.append({"text": doc, **metadata, "distance": distance,
                         "page_number": metadata.get("page_number", -1) if metadata.get("page_number", -1) >= 1 else None})
        return hits

    def remove(self, document_id):
        collection = self._get_collection()
        collection.delete(where={"document_id": str(document_id)})
        info = self._catalog.pop(str(document_id), None)
        self._save_catalog()
        return info is not None

    def status(self):
        try:
            count = self._get_collection().count()
        except Exception:
            count = 0
        return {"indexed_documents": len(self._catalog), "chunks": count, "storage": str(self.root)}
