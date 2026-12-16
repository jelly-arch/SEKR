"""Tests for Outbox + SyncEngine + FileAdapter integration."""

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
    TrustTier,
)
from publishing.adapters.file_adapter import FileAdapter
from publishing.outbox import EventStatus, EventType, Outbox
from publishing.sync_engine import SyncEngine


@pytest.fixture
def store(tmp_path: Path) -> KnowledgeStore:
    return KnowledgeStore(db_path=tmp_path / "test.db")


@pytest.fixture
def adapter(tmp_path: Path) -> FileAdapter:
    a = FileAdapter(root=tmp_path / "index")
    a.connect()
    return a


def _rec(kid: str = "ADR-1001", title: str = "Test ADR") -> KnowledgeRecord:
    return KnowledgeRecord(
        id=kid,
        type=KnowledgeType.ADR,
        title=title,
        project="demo",
        status=KnowledgeStatus.ACCEPTED,
        trust_tier=TrustTier.AUTHORITATIVE,
        content=KnowledgeContent(summary="summary for " + kid),
    )


def test_outbox_enqueue_and_claim(store: KnowledgeStore) -> None:
    outbox = Outbox(store)
    eid = outbox.enqueue("ADR-1001", EventType.KNOWLEDGE_UPDATED, checksum="sha256:abc")
    assert eid
    batch = outbox.claim_batch(limit=10)
    assert len(batch) == 1
    assert batch[0].status == EventStatus.PROCESSING.value
    batch2 = outbox.claim_batch(limit=10)
    assert len(batch2) == 0


def test_sync_upsert_and_idempotent_skip(store: KnowledgeStore, adapter: FileAdapter) -> None:
    engine = SyncEngine(store, adapter, platform_name="file")
    rec = _rec()
    store.upsert(rec)
    engine.publish_record(rec)
    r1 = engine.run_once()
    assert r1.processed == 1
    assert r1.succeeded == 1
    assert adapter.get_document("ADR-1001") is not None

    engine.publish_record(rec)
    r2 = engine.run_once()
    assert r2.processed == 1
    assert r2.skipped == 1
    assert r2.succeeded == 1


def test_sync_delete(store: KnowledgeStore, adapter: FileAdapter) -> None:
    engine = SyncEngine(store, adapter, platform_name="file")
    rec = _rec()
    store.upsert(rec)
    engine.publish_record(rec)
    engine.run_once()
    assert adapter.get_document("ADR-1001") is not None

    engine.publish_delete("ADR-1001")
    r = engine.run_once()
    assert r.succeeded == 1
    assert adapter.get_document("ADR-1001") is None


def test_sync_retry_then_dead(store: KnowledgeStore, tmp_path: Path) -> None:
    class BoomAdapter(FileAdapter):
        def upsert_document(self, document):  # type: ignore[no-untyped-def]
            raise RuntimeError("boom")

    adapter = BoomAdapter(root=tmp_path / "boom")
    adapter.connect()
    engine = SyncEngine(store, adapter, platform_name="boom", max_retries=2)
    rec = _rec()
    store.upsert(rec)
    engine.publish_record(rec)

    r1 = engine.run_once()
    assert r1.retried == 1
    r2 = engine.run_once()
    assert r2.dead == 1
    dead = Outbox(store).list_dead()
    assert len(dead) == 1
    assert "boom" in (dead[0].last_error or "")


def test_requeue_dead(store: KnowledgeStore, adapter: FileAdapter, tmp_path: Path) -> None:
    class Flaky(FileAdapter):
        def __init__(self, *a, **k):  # type: ignore[no-untyped-def]
            super().__init__(*a, **k)
            self.calls = 0

        def upsert_document(self, document):  # type: ignore[no-untyped-def]
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("first fail")
            return super().upsert_document(document)

    flaky = Flaky(root=tmp_path / "flaky")
    flaky.connect()
    engine = SyncEngine(store, flaky, platform_name="flaky", max_retries=1)
    rec = _rec()
    store.upsert(rec)
    engine.publish_record(rec)
    r1 = engine.run_once()
    assert r1.dead == 1

    outbox = Outbox(store, max_retries=3)
    dead = outbox.list_dead()
    assert outbox.requeue_dead(dead[0].event_id)

    engine2 = SyncEngine(store, flaky, platform_name="flaky", max_retries=3)
    r2 = engine2.run_once()
    assert r2.succeeded == 1
    assert flaky.get_document("ADR-1001") is not None
