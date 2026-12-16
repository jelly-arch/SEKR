"""Local-first knowledge retrieval.

Priority:
1. Exact get by ID
2. Relationship traversal (graph path on SQLite)
3. Keyword filter over Canonical Store
4. Optional external adapter search (RAG platform) as extension point
"""

from __future__ import annotations

from typing import Any, Optional, Protocol

from core.knowledge.models import KnowledgeRecord
from core.knowledge.store import KnowledgeStore
from retrieval.filters import RetrievalFilters, matches_filters
from retrieval.result import RetrievedItem, RetrievalResponse


class SearchBackend(Protocol):
    """Optional external RAG / platform search."""

    def search(
        self,
        query: str,
        *,
        filters: Optional[dict[str, Any]] = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        ...


class KnowledgeRetriever:
    def __init__(
        self,
        store: KnowledgeStore,
        *,
        external: Optional[SearchBackend] = None,
        external_name: str = "adapter",
    ) -> None:
        self.store = store
        self.external = external
        self.external_name = external_name

    def get(self, knowledge_id: str) -> Optional[RetrievedItem]:
        rec = self.store.get(knowledge_id)
        if rec is None:
            return None
        return self._to_item(rec, score=1.0, score_source="exact")

    def get_related(
        self,
        knowledge_id: str,
        *,
        rel_types: Optional[list[str]] = None,
        direction: str = "outgoing",
        depth: int = 1,
        filters: Optional[RetrievalFilters] = None,
        limit: int = 50,
    ) -> RetrievalResponse:
        filters = filters or RetrievalFilters()
        seen: set[str] = set()
        items: list[RetrievedItem] = []
        frontier = [knowledge_id]

        for _ in range(max(1, depth)):
            next_frontier: list[str] = []
            for kid in frontier:
                edges: list[dict[str, Any]] = []
                if direction in ("outgoing", "both"):
                    for e in self.store.get_related(kid, rel_types=rel_types):
                        edges.append(e)
                        tid = e["target"]
                        if tid not in seen:
                            next_frontier.append(tid)
                if direction in ("incoming", "both"):
                    for e in self.store.get_incoming(kid, rel_types=rel_types):
                        edges.append(
                            {"type": e["type"], "target": e["source"], "note": e.get("note")}
                        )
                        sid = e["source"]
                        if sid not in seen:
                            next_frontier.append(sid)

                for e in edges:
                    tid = e["target"]
                    if tid in seen:
                        continue
                    seen.add(tid)
                    rec = self.store.get(tid)
                    if rec is None:
                        continue
                    if not matches_filters(
                        status=rec.status.value,
                        trust_tier=int(rec.trust_tier),
                        knowledge_type=rec.type.value,
                        project=rec.project,
                        filters=filters,
                    ):
                        continue
                    item = self._to_item(rec, score=1.0, score_source="relationship")
                    item.metadata["via"] = {
                        "from": kid,
                        "type": e["type"],
                        "note": e.get("note"),
                    }
                    items.append(item)
                    if len(items) >= limit:
                        break
                if len(items) >= limit:
                    break
            frontier = next_frontier
            if len(items) >= limit:
                break

        return RetrievalResponse(
            query=f"related:{knowledge_id}",
            items=items[:limit],
            total=len(items[:limit]),
            filters_applied=filters.to_dict(),
            backend="local",
        )

    def search(
        self,
        query: str,
        *,
        filters: Optional[RetrievalFilters] = None,
        limit: int = 10,
        use_external: bool = False,
    ) -> RetrievalResponse:
        filters = filters or RetrievalFilters()
        q = (query or "").strip().lower()
        items: list[RetrievedItem] = []

        candidates = self.store.list(
            project=filters.project,
            status=filters.normalized().statuses,
            trust_tier=filters.normalized().trust_tiers,
            limit=1000,
        )
        for rec in candidates:
            if filters.knowledge_types and rec.type.value not in filters.knowledge_types:
                continue
            hay = " ".join(
                [
                    rec.id.lower(),
                    rec.title.lower(),
                    rec.content.summary.lower(),
                    (rec.content.body or "").lower(),
                    " ".join(str(t).lower() for t in (rec.metadata.get("tags") or [])),
                ]
            )
            if not q or q in hay:
                score = 1.0
                if q and q in rec.id.lower():
                    score = 1.5
                elif q and q in rec.title.lower():
                    score = 1.3
                items.append(self._to_item(rec, score=score, score_source="keyword"))

        items.sort(key=lambda x: x.score, reverse=True)
        items = items[:limit]
        backend = "local"

        if use_external and self.external is not None:
            try:
                ext_hits = self.external.search(
                    query,
                    filters={
                        "trust_tier": filters.normalized().trust_tiers,
                        "status": filters.normalized().statuses,
                        "project": filters.project,
                    },
                    limit=limit,
                )
                backend = f"local+{self.external_name}"
                known = {i.knowledge_id for i in items}
                for h in ext_hits:
                    kid = h.get("knowledge_id") or h.get("document_id") or h.get("id")
                    if not kid or kid in known:
                        continue
                    rec = self.store.get(str(kid))
                    if rec and matches_filters(
                        status=rec.status.value,
                        trust_tier=int(rec.trust_tier),
                        knowledge_type=rec.type.value,
                        project=rec.project,
                        filters=filters,
                    ):
                        items.append(
                            self._to_item(
                                rec,
                                score=float(h.get("score") or 0.5),
                                score_source="vector",
                            )
                        )
                        known.add(str(kid))
                items.sort(key=lambda x: x.score, reverse=True)
                items = items[:limit]
            except Exception as exc:  # noqa: BLE001
                backend = f"local(external_error:{exc})"

        return RetrievalResponse(
            query=query,
            items=items,
            total=len(items),
            filters_applied=filters.to_dict(),
            backend=backend,
        )

    def trace_path(
        self,
        start_id: str,
        end_id: str,
        *,
        max_depth: int = 4,
    ) -> list[dict[str, Any]]:
        if start_id == end_id:
            return [{"id": start_id}]
        from collections import deque

        q: deque[tuple[str, list[dict[str, Any]]]] = deque()
        q.append((start_id, [{"id": start_id}]))
        visited = {start_id}
        while q:
            node, path = q.popleft()
            if len(path) > max_depth + 1:
                continue
            for e in self.store.get_related(node):
                tid = e["target"]
                step = {"id": tid, "via": e["type"], "from": node}
                if tid == end_id:
                    return path + [step]
                if tid not in visited:
                    visited.add(tid)
                    q.append((tid, path + [step]))
            for e in self.store.get_incoming(node):
                sid = e["source"]
                step = {"id": sid, "via": e["type"], "from": node, "direction": "incoming"}
                if sid == end_id:
                    return path + [step]
                if sid not in visited:
                    visited.add(sid)
                    q.append((sid, path + [step]))
        return []

    def _to_item(
        self, rec: KnowledgeRecord, *, score: float, score_source: str
    ) -> RetrievedItem:
        return RetrievedItem(
            knowledge_id=rec.id,
            title=rec.title,
            type=rec.type.value,
            status=rec.status.value,
            trust_tier=int(rec.trust_tier),
            summary=rec.content.summary,
            score=score,
            score_source=score_source,
            project=rec.project,
            authority=rec.authority.value if rec.authority else None,
            relationships=[r.to_dict() for r in rec.relationships],
            evidence=[e.to_dict() for e in rec.evidence],
            metadata={
                "tags": rec.metadata.get("tags") or [],
                "content_hash": rec.content_hash() if hasattr(rec, "content_hash") else None,
            },
        )
