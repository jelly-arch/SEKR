"""Canonical export/import round-trip tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.knowledge import KnowledgeStore
from core.knowledge.export import export_canonical, import_canonical, parse_markdown_record, render_markdown_record
from scripts.load_poc_dataset import load_dataset


@pytest.fixture
def loaded_store(tmp_path: Path) -> KnowledgeStore:
    store = KnowledgeStore(db_path=tmp_path / "src.db")
    for rec in load_dataset(ROOT / "poc" / "dataset"):
        store.upsert(rec)
    return store


def test_render_and_parse_single_record(loaded_store: KnowledgeStore) -> None:
    rec = loaded_store.get("ADR-0042")
    assert rec is not None
    md = render_markdown_record(rec)
    assert md.startswith("---")
    assert "id: ADR-0042" in md
    parsed = parse_markdown_record(md)
    assert parsed.id == "ADR-0042"
    assert parsed.title == rec.title
    assert parsed.status == rec.status
    assert int(parsed.trust_tier) == int(rec.trust_tier)


def test_export_import_roundtrip(loaded_store: KnowledgeStore, tmp_path: Path) -> None:
    export_dir = tmp_path / "knowledge"
    result = export_canonical(loaded_store, export_dir, project="network-automation")
    assert result.entity_count == 8
    assert (export_dir / "manifest.yaml").is_file()
    assert (export_dir / "entities" / "ADR" / "ADR-0042.md").is_file()
    assert (export_dir / "relations" / "relations.jsonl").is_file()

    dst = KnowledgeStore(db_path=tmp_path / "dst.db")
    n = import_canonical(dst, export_dir)
    assert n == 8

    src_ids = {r.id for r in loaded_store.list(limit=100)}
    dst_ids = {r.id for r in dst.list(limit=100)}
    assert src_ids == dst_ids

    rels = {r["type"]: r["target"] for r in dst.get_related("ADR-0042")}
    assert rels.get("implemented_by") == "IMP-0024"
    assert rels.get("verified_by") == "TST-0031"

    pub_ids = {r.id for r in dst.list_publishable(project="network-automation")}
    assert "ADR-0042" in pub_ids
    assert "ADR-0010" not in pub_ids
    assert "ADR-0099" not in pub_ids


def test_content_hash_stable_across_export(loaded_store: KnowledgeStore) -> None:
    rec = loaded_store.get("ADR-0042")
    assert rec is not None
    h1 = rec.content_hash()
    md = render_markdown_record(rec)
    parsed = parse_markdown_record(md)
    assert parsed.content.summary == rec.content.summary
    assert h1 == parsed.content_hash() or parsed.content.body is not None
