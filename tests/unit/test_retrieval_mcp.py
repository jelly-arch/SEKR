"""Tests for local retrieval and read-only MCP tools."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.knowledge import KnowledgeStore
from mcp.tools.knowledge import KnowledgeTools
from retrieval import KnowledgeRetriever, RetrievalFilters
from scripts.load_poc_dataset import load_dataset


@pytest.fixture
def store(tmp_path: Path) -> KnowledgeStore:
    s = KnowledgeStore(db_path=tmp_path / "ret.db")
    for rec in load_dataset(ROOT / "poc" / "dataset"):
        s.upsert(rec)
    return s


def test_search_defaults_exclude_superseded_and_candidates(store: KnowledgeStore) -> None:
    r = KnowledgeRetriever(store)
    resp = r.search("transaction", filters=RetrievalFilters(project="network-automation"))
    ids = {i.knowledge_id for i in resp.items}
    assert "ADR-0042" in ids
    assert "ADR-0010" not in ids
    assert "ADR-0099" not in ids


def test_get_related_adr0042(store: KnowledgeStore) -> None:
    r = KnowledgeRetriever(store)
    resp = r.get_related("ADR-0042")
    targets = {i.knowledge_id for i in resp.items}
    assert "IMP-0024" in targets
    assert "TST-0031" in targets


def test_trace_path_req_to_test(store: KnowledgeStore) -> None:
    r = KnowledgeRetriever(store)
    path = r.trace_path("REQ-0107", "TST-0031")
    ids = [p["id"] for p in path]
    assert ids[0] == "REQ-0107"
    assert ids[-1] == "TST-0031"
    assert "ADR-0042" in ids


def test_mcp_tools_readonly_surface(store: KnowledgeStore) -> None:
    tools = KnowledgeTools(store)
    names = {t["name"] for t in tools.list_tools()}
    assert names == {
        "get_knowledge",
        "search_knowledge",
        "get_related_knowledge",
        "trace_knowledge_path",
    }
    assert not any(n.startswith(("upsert", "delete", "publish", "write")) for n in names)

    got = tools.get_knowledge("ADR-0042")
    assert got["found"] is True
    assert got["item"]["knowledge_id"] == "ADR-0042"

    related = tools.get_related_knowledge("ADR-0042")
    assert related["total"] >= 2

    traced = tools.trace_knowledge_path("REQ-0107", "TST-0031")
    assert traced["found"] is True
