"""Unit tests for Canonical Knowledge Store."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.knowledge import (
    KnowledgeContent,
    KnowledgeRecord,
    KnowledgeStatus,
    KnowledgeStore,
    KnowledgeType,
    RelationType,
    Relationship,
    TrustTier,
)


@pytest.fixture
def store(tmp_path: Path) -> KnowledgeStore:
    return KnowledgeStore(db_path=tmp_path / "test.db")


def _sample(kid: str = "ADR-0001", status: KnowledgeStatus = KnowledgeStatus.ACCEPTED) -> KnowledgeRecord:
    return KnowledgeRecord(
        id=kid,
        type=KnowledgeType.ADR,
        title="Sample ADR",
        project="demo",
        status=status,
        trust_tier=TrustTier.AUTHORITATIVE,
        content=KnowledgeContent(summary="A sample decision."),
        relationships=[
            Relationship(type=RelationType.IMPLEMENTED_BY, target="IMP-0001"),
        ],
    )


def test_upsert_and_get(store: KnowledgeStore) -> None:
    rec = _sample()
    stored = store.upsert(rec)
    assert stored.id == "ADR-0001"
    assert stored.status == KnowledgeStatus.ACCEPTED
    assert stored.metadata.get("checksum")

    fetched = store.get("ADR-0001")
    assert fetched is not None
    assert fetched.title == "Sample ADR"
    assert len(fetched.relationships) == 1
    assert fetched.relationships[0].target == "IMP-0001"


def test_idempotent_upsert(store: KnowledgeStore) -> None:
    store.upsert(_sample())
    rec2 = _sample()
    rec2.title = "Updated title"
    store.upsert(rec2)
    fetched = store.get("ADR-0001")
    assert fetched is not None
    assert fetched.title == "Updated title"


def test_list_publishable(store: KnowledgeStore) -> None:
    store.upsert(_sample("ADR-0001", KnowledgeStatus.ACCEPTED))
    store.upsert(_sample("ADR-0002", KnowledgeStatus.PROPOSED))
    cand = _sample("ADR-0003", KnowledgeStatus.ACCEPTED)
    cand.trust_tier = TrustTier.CANDIDATE
    store.upsert(cand)

    pub = store.list_publishable(project="demo")
    ids = {r.id for r in pub}
    assert "ADR-0001" in ids
    assert "ADR-0002" not in ids
    assert "ADR-0003" not in ids


def test_relationships_roundtrip(store: KnowledgeStore) -> None:
    store.upsert(_sample())
    rels = store.get_related("ADR-0001")
    assert len(rels) == 1
    assert rels[0]["type"] == "implemented_by"
    assert rels[0]["target"] == "IMP-0001"


def test_delete(store: KnowledgeStore) -> None:
    store.upsert(_sample())
    assert store.delete("ADR-0001") is True
    assert store.get("ADR-0001") is None


def test_checksum_stable(store: KnowledgeStore) -> None:
    rec = _sample()
    c1 = rec.compute_checksum()
    c2 = rec.compute_checksum()
    assert c1 == c2
    assert c1.startswith("sha256:")
