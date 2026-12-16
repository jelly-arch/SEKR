#!/usr/bin/env python3
"""Load poc/dataset/*.json into the Canonical Knowledge Store.

Usage (repo root):
    python -m scripts.load_poc_dataset
    python -m scripts.load_poc_dataset --db /tmp/sekr_poc.db --publish
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.knowledge import KnowledgeRecord, KnowledgeStore
from publishing.adapters.file_adapter import FileAdapter
from publishing.contracts import SearchQuery
from publishing.sync_engine import SyncEngine


def load_dataset(dataset_dir: Path) -> list[KnowledgeRecord]:
    records: list[KnowledgeRecord] = []
    for path in sorted(dataset_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        records.append(KnowledgeRecord.from_dict(data))
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description="Load SEKR PoC dataset")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=ROOT / "poc" / "dataset",
        help="Directory of knowledge JSON files",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=ROOT / "poc" / "results" / "sekr_poc.db",
        help="SQLite path for Canonical Store",
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Also run Outbox+SyncEngine into a FileAdapter index",
    )
    parser.add_argument(
        "--index",
        type=Path,
        default=ROOT / "poc" / "results" / "file_index",
        help="File adapter root when --publish is set",
    )
    args = parser.parse_args()

    records = load_dataset(args.dataset)
    if not records:
        print(f"No JSON records under {args.dataset}")
        return 1

    args.db.parent.mkdir(parents=True, exist_ok=True)
    store = KnowledgeStore(db_path=args.db)

    print(f"Dataset : {args.dataset}")
    print(f"Canonical DB : {args.db}")
    print(f"Loading {len(records)} records...\n")

    for rec in records:
        store.upsert(rec)
        print(f"  upsert {rec.id:12} status={rec.status.value:12} tier={int(rec.trust_tier)}")

    publishable = store.list_publishable(project="network-automation")
    print(f"\nPublishable (Tier-1 + ACCEPTED/IMPLEMENTED/VERIFIED): {len(publishable)}")
    for r in publishable:
        print(f"  - {r.id}: {r.title}")

    if args.publish:
        adapter = FileAdapter(root=args.index)
        adapter.connect()
        engine = SyncEngine(store, adapter, platform_name="file")
        for r in publishable:
            engine.publish_record(r)
        result = engine.run_once(batch_size=100)
        print(
            f"\nPublish: processed={result.processed} succeeded={result.succeeded} "
            f"skipped={result.skipped} dead={result.dead}"
        )
        if result.errors:
            for e in result.errors:
                print(f"  error: {e}")

        resp = adapter.search(
            SearchQuery(query="rollback", filters={"trust_tier": [1]}, limit=10)
        )
        print("\nFile search 'rollback' (tier=1):")
        for h in resp.results:
            print(f"  {h.knowledge_id}: {h.title} score={h.score}")

    rels = store.get_related("ADR-0042")
    print("\nRelationships from ADR-0042:")
    for rel in rels:
        print(f"  {rel['type']} -> {rel['target']}")

    print("\nDone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
