"""Validate PoC dataset loads and respects Tier / relationship expectations."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.knowledge import KnowledgeStore
from scripts.load_poc_dataset import load_dataset


DATASET = ROOT / "poc" / "dataset"


def test_dataset_files_present() -> None:
    files = list(DATASET.glob("*.json"))
    assert len(files) >= 8


def test_each_record_parses() -> None:
    records = load_dataset(DATASET)
    ids = {r.id for r in records}
    assert "ADR-0042" in ids
    assert "ADR-0010" in ids
    assert "ADR-0099" in ids


def test_load_into_store(tmp_path: Path) -> None:
    store = KnowledgeStore(db_path=tmp_path / "poc.db")
    for rec in load_dataset(DATASET):
        store.upsert(rec)

    pub = store.list_publishable(project="network-automation")
    pub_ids = {r.id for r in pub}
    assert "ADR-0042" in pub_ids
    assert "IMP-0024" in pub_ids
    assert "TST-0031" in pub_ids
    assert "ADR-0010" not in pub_ids
    assert "ADR-0099" not in pub_ids


def test_adr0042_relationships(tmp_path: Path) -> None:
    store = KnowledgeStore(db_path=tmp_path / "poc.db")
    for rec in load_dataset(DATASET):
        store.upsert(rec)
    rels = store.get_related("ADR-0042")
    types = {r["type"]: r["target"] for r in rels}
    assert types.get("implemented_by") == "IMP-0024"
    assert types.get("verified_by") == "TST-0031"


def test_ground_truth_covers_questions() -> None:
    questions = (ROOT / "poc" / "questions.yaml").read_text(encoding="utf-8")
    answers = json.loads(
        (ROOT / "poc" / "ground-truth" / "answers.json").read_text(encoding="utf-8")
    )
    for qid in ("Q001", "Q003", "Q006", "Q009", "Q010"):
        assert qid in answers["answers"]
        assert qid in questions
