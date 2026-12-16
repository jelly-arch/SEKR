"""File-based adapter for local verification and PoC without a real RAG platform.

Writes publishing documents as JSON files under a root directory.
Useful for testing Outbox → Adapter flow and checksum idempotency.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from publishing.base import BaseAdapter
from publishing.contracts import AdapterCapabilities, SearchQuery, SearchResponse, SearchResultItem


class FileAdapter(BaseAdapter):
    name = "file"

    def __init__(self, root: str | Path = "poc/results/file_index") -> None:
        super().__init__()
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def connect(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self._connected = True

    def health_check(self) -> bool:
        return self._connected and self.root.exists()

    def capabilities(self) -> AdapterCapabilities:
        return AdapterCapabilities(
            document_upsert=True,
            document_delete=True,
            metadata_filter=True,
            keyword_search=True,
            incremental_sync=True,
            collection_isolation=True,
        )

    def _path_for(self, document_id: str) -> Path:
        safe = document_id.replace("/", "_")
        return self.root / f"{safe}.json"

    def create_collection(self, collection: str) -> None:
        (self.root / collection).mkdir(parents=True, exist_ok=True)

    def upsert_document(self, document: dict[str, Any]) -> None:
        doc_id = document["document_id"]
        path = self._path_for(doc_id)
        path.write_text(
            json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )

    def delete_document(self, document_id: str) -> None:
        path = self._path_for(document_id)
        if path.exists():
            path.unlink()

    def get_document(self, document_id: str) -> Optional[dict[str, Any]]:
        path = self._path_for(document_id)
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def search(self, query: SearchQuery) -> SearchResponse:
        """Naive keyword search over stored JSON files (for local testing only)."""
        q = (query.query or "").lower()
        limit = query.limit or 10
        results: list[SearchResultItem] = []

        filters = query.filters or {}
        allowed_tiers = set(filters.get("trust_tier") or [])
        allowed_status = set(filters.get("status") or [])

        for path in sorted(self.root.glob("*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            if allowed_tiers and doc.get("trust_tier") not in allowed_tiers:
                continue
            if allowed_status and doc.get("status") not in allowed_status:
                continue
            hay = " ".join(
                [
                    str(doc.get("title", "")),
                    str(doc.get("content", "")),
                    str(doc.get("document_id", "")),
                ]
            ).lower()
            if q and q not in hay:
                continue
            results.append(
                SearchResultItem(
                    knowledge_id=doc["document_id"],
                    title=doc.get("title", ""),
                    content=doc.get("content", "")[:500],
                    status=doc.get("status", ""),
                    trust_tier=int(doc.get("trust_tier", 3)),
                    score=1.0 if q and q in hay else 0.5,
                    score_source="file_keyword",
                    metadata=doc.get("metadata") or {},
                )
            )
            if len(results) >= limit:
                break

        return SearchResponse(results=results)

    def rebuild_collection(self, collection: str) -> None:
        pass
