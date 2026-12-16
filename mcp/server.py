#!/usr/bin/env python3
"""SEKR read-only MCP-style knowledge server.

Usage:
  python -m mcp.server --db /tmp/sekr.db list-tools
  python -m mcp.server --db /tmp/sekr.db call get_knowledge '{\"knowledge_id\":\"ADR-0042\"}'
  python -m mcp.server demo
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.knowledge.store import KnowledgeStore
from mcp.tools.knowledge import KnowledgeTools


def _build_tools(db_path: Path) -> KnowledgeTools:
    store = KnowledgeStore(db_path=db_path)
    return KnowledgeTools(store)


def cmd_list_tools(tools: KnowledgeTools) -> int:
    print(json.dumps(tools.list_tools(), ensure_ascii=False, indent=2))
    return 0


def cmd_call(tools: KnowledgeTools, name: str, args_json: str) -> int:
    args = json.loads(args_json) if args_json else {}
    result = tools.call(name, args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if "error" not in result else 1


def cmd_demo() -> int:
    from scripts.load_poc_dataset import load_dataset

    tmp = Path(tempfile.mkdtemp(prefix="sekr_mcp_"))
    db = tmp / "sekr.db"
    store = KnowledgeStore(db_path=db)
    for rec in load_dataset(ROOT / "poc" / "dataset"):
        store.upsert(rec)
    tools = KnowledgeTools(store)

    print("=== list_tools ===")
    print([t["name"] for t in tools.list_tools()])

    print("\n=== get_knowledge ADR-0042 ===")
    print(json.dumps(tools.get_knowledge("ADR-0042"), ensure_ascii=False, indent=2)[:800])

    print("\n=== search_knowledge 'rollback' ===")
    print(json.dumps(tools.search_knowledge("rollback"), ensure_ascii=False, indent=2)[:800])

    print("\n=== get_related_knowledge ADR-0042 ===")
    print(json.dumps(tools.get_related_knowledge("ADR-0042"), ensure_ascii=False, indent=2)[:800])

    print("\n=== trace_knowledge_path REQ-0107 -> TST-0031 ===")
    print(json.dumps(tools.trace_knowledge_path("REQ-0107", "TST-0031"), ensure_ascii=False, indent=2))

    print(f"\nDemo DB: {db}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="SEKR read-only knowledge MCP tools")
    parser.add_argument("--db", type=Path, default=None, help="Path to Canonical SQLite DB")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list-tools", help="List tool specs as JSON")
    p_call = sub.add_parser("call", help="Call a tool")
    p_call.add_argument("name")
    p_call.add_argument("arguments", nargs="?", default="{}")
    sub.add_parser("demo", help="Load PoC dataset and run sample tool calls")

    args = parser.parse_args()
    if args.cmd == "demo":
        return cmd_demo()

    if args.db is None:
        print("--db is required unless using demo", file=sys.stderr)
        return 2

    tools = _build_tools(args.db)
    if args.cmd == "list-tools":
        return cmd_list_tools(tools)
    if args.cmd == "call":
        return cmd_call(tools, args.name, args.arguments)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
