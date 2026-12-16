"""Read-only MCP tool handlers for SEKR knowledge access.

All tools are read-only. No tool may mutate the Canonical Store or publish.
"""

from __future__ import annotations

from typing import Any, Optional

from core.knowledge.store import KnowledgeStore
from retrieval.filters import RetrievalFilters
from retrieval.service import KnowledgeRetriever


TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "get_knowledge",
        "description": (
            "Get a single knowledge record by stable SEKR ID (e.g. ADR-0042). "
            "Returns title, status, trust tier, summary, relationships and evidence."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "knowledge_id": {"type": "string", "description": "Stable ID such as ADR-0042"},
            },
            "required": ["knowledge_id"],
        },
    },
    {
        "name": "search_knowledge",
        "description": (
            "Search canonical engineering knowledge. By default only Tier-1 "
            "publishable records (ACCEPTED/IMPLEMENTED/VERIFIED) are returned. "
            "Set include_candidates/include_historical explicitly to widen scope."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "project": {"type": "string"},
                "limit": {"type": "integer", "default": 10},
                "include_candidates": {"type": "boolean", "default": False},
                "include_historical": {"type": "boolean", "default": False},
                "use_external": {
                    "type": "boolean",
                    "default": False,
                    "description": "If true and an external RAG adapter is configured, merge its hits",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_related_knowledge",
        "description": (
            "Traverse exact relationships from a knowledge ID (implements, verified_by, etc.). "
            "Uses the local relationship graph, not vector similarity."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "knowledge_id": {"type": "string"},
                "rel_types": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional relation type filter",
                },
                "direction": {
                    "type": "string",
                    "enum": ["outgoing", "incoming", "both"],
                    "default": "outgoing",
                },
                "depth": {"type": "integer", "default": 1},
                "limit": {"type": "integer", "default": 20},
                "include_candidates": {"type": "boolean", "default": False},
            },
            "required": ["knowledge_id"],
        },
    },
    {
        "name": "trace_knowledge_path",
        "description": (
            "Find a relationship path between two knowledge IDs "
            "(e.g. REQ-0107 to TST-0031). Local graph BFS only."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "start_id": {"type": "string"},
                "end_id": {"type": "string"},
                "max_depth": {"type": "integer", "default": 4},
            },
            "required": ["start_id", "end_id"],
        },
    },
]


class KnowledgeTools:
    """Callable tool surface used by MCP server and CLI."""

    def __init__(self, store: KnowledgeStore, retriever: Optional[KnowledgeRetriever] = None) -> None:
        self.store = store
        self.retriever = retriever or KnowledgeRetriever(store)

    def list_tools(self) -> list[dict[str, Any]]:
        return list(TOOL_SPECS)

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        handlers = {
            "get_knowledge": self.get_knowledge,
            "search_knowledge": self.search_knowledge,
            "get_related_knowledge": self.get_related_knowledge,
            "trace_knowledge_path": self.trace_knowledge_path,
        }
        if name not in handlers:
            return {"error": f"unknown tool: {name}"}
        return handlers[name](**(arguments or {}))

    def get_knowledge(self, knowledge_id: str) -> dict[str, Any]:
        item = self.retriever.get(knowledge_id)
        if item is None:
            return {"found": False, "knowledge_id": knowledge_id}
        return {"found": True, "item": item.to_dict()}

    def search_knowledge(
        self,
        query: str,
        project: Optional[str] = None,
        limit: int = 10,
        include_candidates: bool = False,
        include_historical: bool = False,
        use_external: bool = False,
    ) -> dict[str, Any]:
        filters = RetrievalFilters(
            project=project,
            include_candidates=include_candidates,
            include_historical=include_historical,
        )
        resp = self.retriever.search(
            query, filters=filters, limit=limit, use_external=use_external
        )
        return resp.to_dict()

    def get_related_knowledge(
        self,
        knowledge_id: str,
        rel_types: Optional[list[str]] = None,
        direction: str = "outgoing",
        depth: int = 1,
        limit: int = 20,
        include_candidates: bool = False,
    ) -> dict[str, Any]:
        filters = RetrievalFilters(include_candidates=include_candidates)
        resp = self.retriever.get_related(
            knowledge_id,
            rel_types=rel_types,
            direction=direction,
            depth=depth,
            filters=filters,
            limit=limit,
        )
        return resp.to_dict()

    def trace_knowledge_path(
        self, start_id: str, end_id: str, max_depth: int = 4
    ) -> dict[str, Any]:
        path = self.retriever.trace_path(start_id, end_id, max_depth=max_depth)
        return {
            "start_id": start_id,
            "end_id": end_id,
            "found": bool(path) and path[-1].get("id") == end_id,
            "path": path,
        }
