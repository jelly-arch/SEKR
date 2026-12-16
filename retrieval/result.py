"""Retrieval result types."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional


@dataclass
class RetrievedItem:
    knowledge_id: str
    title: str
    type: str
    status: str
    trust_tier: int
    summary: str
    score: float = 1.0
    score_source: str = "exact"
    project: Optional[str] = None
    authority: Optional[str] = None
    relationships: list[dict[str, Any]] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RetrievalResponse:
    query: str
    items: list[RetrievedItem] = field(default_factory=list)
    total: int = 0
    filters_applied: dict[str, Any] = field(default_factory=dict)
    backend: str = "local"

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "total": self.total or len(self.items),
            "filters_applied": self.filters_applied,
            "backend": self.backend,
            "items": [i.to_dict() for i in self.items],
        }
