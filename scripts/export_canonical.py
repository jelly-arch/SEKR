#!/usr/bin/env python3
"""Export or import Canonical Knowledge directory.

Usage:
  python -m scripts.export_canonical export --db /tmp/sekr.db --out /tmp/knowledge
  python -m scripts.export_canonical import --db /tmp/sekr_restored.db --from /tmp/knowledge
  python -m scripts.export_canonical roundtrip --dataset poc/dataset --out /tmp/knowledge
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.knowledge import KnowledgeStore
from core.knowledge.export import export_canonical, import_canonical
from scripts.load_poc_dataset import load_dataset


def cmd_export(args: argparse.Namespace) -> int:
    store = KnowledgeStore(db_path=args.db)
    result = export_canonical(store, args.out, project=args.project)
    print(f"Exported {result.entity_count} entities -> {result.export_dir}")
    print(f"  relationships: {result.relationship_count}")
    print(f"  evidence:      {result.evidence_count}")
    print(f"  sources:       {result.source_count}")
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    store = KnowledgeStore(db_path=args.db)
    n = import_canonical(store, args.source)
    print(f"Imported {n} entities into {args.db}")
    return 0


def cmd_roundtrip(args: argparse.Namespace) -> int:
    src_db = Path(args.work) / "src.db"
    out_dir = Path(args.out)
    dst_db = Path(args.work) / "dst.db"
    src_db.parent.mkdir(parents=True, exist_ok=True)

    src = KnowledgeStore(db_path=src_db)
    records = load_dataset(Path(args.dataset))
    for r in records:
        src.upsert(r)

    result = export_canonical(src, out_dir, project=args.project)
    print(f"Export: {result.entity_count} entities -> {out_dir}")

    dst = KnowledgeStore(db_path=dst_db)
    n = import_canonical(dst, out_dir)
    print(f"Import: {n} entities -> {dst_db}")

    src_ids = {r.id for r in src.list(limit=10000)}
    dst_ids = {r.id for r in dst.list(limit=10000)}
    missing = src_ids - dst_ids
    extra = dst_ids - src_ids
    if missing or extra or n != len(records):
        print("ROUNDTRIP FAILED")
        print("  missing:", sorted(missing))
        print("  extra:", sorted(extra))
        return 1

    rels = dst.get_related("ADR-0042")
    rel_map = {r["type"]: r["target"] for r in rels}
    if rel_map.get("implemented_by") != "IMP-0024":
        print("ROUNDTRIP FAILED: ADR-0042 relationships incomplete", rels)
        return 1

    pub = dst.list_publishable(project="network-automation")
    pub_ids = {r.id for r in pub}
    if "ADR-0010" in pub_ids or "ADR-0099" in pub_ids:
        print("ROUNDTRIP FAILED: tier leakage in publishable set", pub_ids)
        return 1

    print("ROUNDTRIP OK")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="SEKR Canonical Export/Import")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_exp = sub.add_parser("export", help="Export store to directory")
    p_exp.add_argument("--db", type=Path, required=True)
    p_exp.add_argument("--out", type=Path, required=True)
    p_exp.add_argument("--project", default=None)
    p_exp.set_defaults(func=cmd_export)

    p_imp = sub.add_parser("import", help="Import directory into store")
    p_imp.add_argument("--db", type=Path, required=True)
    p_imp.add_argument("--from", dest="source", type=Path, required=True)
    p_imp.set_defaults(func=cmd_import)

    p_rt = sub.add_parser("roundtrip", help="PoC dataset export/import self-test")
    p_rt.add_argument("--dataset", type=Path, default=ROOT / "poc" / "dataset")
    p_rt.add_argument("--out", type=Path, default=Path("/tmp/sekr_canonical_export"))
    p_rt.add_argument("--work", type=Path, default=Path("/tmp/sekr_roundtrip"))
    p_rt.add_argument("--project", default="network-automation")
    p_rt.set_defaults(func=cmd_roundtrip)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
