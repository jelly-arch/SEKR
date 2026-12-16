"""Platform-agnostic publishing contracts and capability declarations."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional, Protocol, runtime_checkable


@dataclass
class AdapterCapabilities:
    """Reported capabilities of a Knowledge Platform Adapter.

    `true` values must be proven by real tests, not marketing claims.
    """

    document_upsert: bool = False
    document_delete: bool = False
    metadata_filter: bool = False
    hybrid_search: bool = False
    keyword_search: bool = False
    vector_search: bool = False
    citation: bool = False
    collection_isolation: bool = False
    incremental_sync: bool = False
    mcp_server: bool = False
    relationship_filtering: bool = False

    def core_ready(self) -> bool:
        """Core capability set required for first-version adoption."""
        return all(
            [
                self.document_upsert,
                self.document_delete,
                self.metadata_filter,
            ]
        )

    def to_dict(self) -> dict[str, bool]:
        return {
            "document_upsert": self.document_upsert,
            "document_delete": self.document_delete,
            "metadata_filter": self.metadata_filter,
            "hybrid_search": self.hybrid_search,
            "keyword_search": self.keyword_search,
            "vector_search": self.vector_search,
            "citation": self.citation,
            "collection_isolation": self.collection_isolation,
            "incremental_sync": self.incremental_sync,
            "mcp_server": self.mcp_server,
            "relationship_filtering": self.relationship_filtering,
        }


@dataclass
class SearchQuery:
    query: str
    scope: Optional[dict[str, Any]] = None
    filters: Optional[dict[str, Any]] = None
    limit: int = 10


@dataclass
class SearchResultItem:
    knowledge_id: str
    title: str
    content: str
    status: str
    trust_tier: int
    score: Optional[float] = None
    score_source: Optional[str] = None
    evidence: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class SearchResponse:
    results: list[SearchResultItem] = field(default_factory=list)


@runtime_checkable
class KnowledgePlatformAdapter(Protocol):
    """Conceptual adapter interface (Core Capability first)."""

    def connect(self) -> None: ...

    def health_check(self) -> bool: ...

    def capabilities(self) -> AdapterCapabilities: ...

    def create_collection(self, collection: str) -> None: ...

    def upsert_document(self, document: dict[str, Any]) -> None: ...

    def delete_document(self, document_id: str) -> None: ...

    def get_document(self, document_id: str) -> Optional[dict[str, Any]]: ...

    def search(self, query: SearchQuery) -> SearchResponse: ...

    def rebuild_collection(self, collection: str) -> None: ...
