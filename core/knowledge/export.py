"""Canonical Export / Import.

Exports the Knowledge Store to a Git-friendly directory:

  knowledge/
    manifest.yaml
    entities/{TYPE}/{ID}.md
    relations/relations.jsonl
    evidence/evidence.jsonl
    sources/sources.jsonl

Import rebuilds records into a KnowledgeStore without any RAG platform.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from core.knowledge.models import KnowledgeRecord
from core.knowledge.store import KnowledgeStore


def _utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _yaml_escape(value: str) -> str:
    if value == "":
        return '""'
    if re.search(r'[:#\[\]{}\n\r]|^\s|\s$', value) or value.lower() in {"true", "false", "null"}:
        return json.dumps(value, ensure_ascii=False)
    return value


def _to_yaml(obj: Any, indent: int = 0) -> str:
    sp = "  " * indent
    if obj is None:
        return "null"
    if isinstance(obj, bool):
        return "true" if obj else "false"
    if isinstance(obj, (int, float)):
        return str(obj)
    if isinstance(obj, str):
        if "\n" in obj:
            lines = obj.split("\n")
            out = "|\n"
            for line in lines:
                out += f"{sp}  {line}\n"
            return out.rstrip("\n")
        return _yaml_escape(obj)
    if isinstance(obj, list):
        if not obj:
            return "[]"
        lines = []
        for item in obj:
            if isinstance(item, (dict, list)):
                nested = _to_yaml(item, indent + 1)
                lines.append(f"{sp}- {nested.lstrip()}")
            else:
                lines.append(f"{sp}- {_to_yaml(item, 0)}")
        return "\n" + "\n".join(lines)
    if isinstance(obj, dict):
        if not obj:
            return "{}"
        lines = []
        for key, val in obj.items():
            if isinstance(val, dict) and val:
                lines.append(f"{sp}{key}:")
                for line in _to_yaml(val, indent + 1).split("\n"):
                    if line.strip():
                        lines.append(line)
            elif isinstance(val, list):
                if not val:
                    lines.append(f"{sp}{key}: []")
                else:
                    lines.append(f"{sp}{key}:")
                    for item in val:
                        lines.append(f"{sp}  - {_to_yaml(item, 0)}")
            else:
                rendered = _to_yaml(val, indent + 1)
                if rendered.startswith("\n"):
                    lines.append(f"{sp}{key}:{rendered}")
                else:
                    lines.append(f"{sp}{key}: {rendered}")
        return "\n".join(lines)
    return _yaml_escape(str(obj))


def _parse_scalar(value: str) -> Any:
    v = value.strip()
    if v in ("null", "~", ""):
        return None
    if v == "true":
        return True
    if v == "false":
        return False
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        try:
            return json.loads(v.replace("'", '"')) if v.startswith("'") else json.loads(v)
        except json.JSONDecodeError:
            return v[1:-1]
    try:
        if "." in v:
            return float(v)
        return int(v)
    except ValueError:
        return v


def _parse_simple_yaml(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("{"):
        return json.loads(stripped)
    data: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(-1, data)]
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        if not raw.strip() or raw.strip().startswith("#"):
            i += 1
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()
        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        container = stack[-1][1]
        if line.startswith("- "):
            item_text = line[2:].strip()
            if isinstance(container, list):
                container.append(_parse_scalar(item_text) if item_text else None)
            i += 1
            continue
        if ":" not in line:
            i += 1
            continue
        key, _, rest = line.partition(":")
        key = key.strip()
        rest = rest.strip()
        if not isinstance(container, dict):
            i += 1
            continue
        if rest in ("|", ">"):
            block_lines = []
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if nxt.strip() and (len(nxt) - len(nxt.lstrip(" "))) <= indent:
                    break
                block_lines.append(nxt[indent + 2 :] if len(nxt) > indent + 2 else nxt.lstrip())
                i += 1
            container[key] = "\n".join(block_lines).rstrip("\n")
            continue
        if rest == "":
            if i + 1 < len(lines):
                nxt = lines[i + 1]
                nxt_indent = len(nxt) - len(nxt.lstrip(" "))
                if nxt.strip().startswith("- ") and nxt_indent > indent:
                    lst: list[Any] = []
                    container[key] = lst
                    stack.append((indent, lst))
                    i += 1
                    continue
                if nxt_indent > indent:
                    child: dict[str, Any] = {}
                    container[key] = child
                    stack.append((indent, child))
                    i += 1
                    continue
            container[key] = None
            i += 1
            continue
        if rest == "[]":
            container[key] = []
        elif rest == "{}":
            container[key] = {}
        else:
            container[key] = _parse_scalar(rest)
        i += 1
    return data


def render_markdown_record(record: KnowledgeRecord) -> str:
    fm: dict[str, Any] = {
        "schema_version": record.metadata.get("schema_version", "1.0"),
        "id": record.id,
        "type": record.type.value,
        "title": record.title,
        "project_id": record.project,
        "status": record.status.value,
        "trust_tier": int(record.trust_tier),
    }
    if record.authority is not None:
        fm["authority"] = record.authority.value if hasattr(record.authority, "value") else record.authority
    if record.verification:
        fm["verification"] = record.verification
    if record.scope:
        fm["scope"] = record.scope.to_dict()
    if record.metadata.get("tags"):
        fm["tags"] = record.metadata["tags"]
    if record.metadata.get("created_at"):
        fm["created_at"] = record.metadata["created_at"]
    if record.metadata.get("updated_at"):
        fm["updated_at"] = record.metadata["updated_at"]
    fm["content_hash"] = record.content_hash()
    fm["summary"] = record.content.summary
    if record.relationships:
        fm["relationships_json"] = json.dumps(
            [
                {
                    "type": r.type.value if hasattr(r.type, "value") else r.type,
                    "target": r.target,
                    **({"note": r.note} if r.note else {}),
                }
                for r in record.relationships
            ],
            ensure_ascii=False,
            separators=(",", ":"),
        )
    if record.evidence:
        fm["evidence_json"] = json.dumps(
            [e.to_dict() for e in record.evidence],
            ensure_ascii=False,
            separators=(",", ":"),
        )
    body = record.content.body or f"# {record.title}\n\n{record.content.summary}\n"
    yaml_block = _to_yaml(fm)
    return f"---\n{yaml_block}\n---\n\n{body.rstrip()}\n"


def parse_markdown_record(text: str) -> KnowledgeRecord:
    if not text.startswith("---"):
        raise ValueError("missing YAML frontmatter")
    parts = text.split("---", 2)
    if len(parts) < 3:
        raise ValueError("invalid frontmatter fences")
    fm = _parse_simple_yaml(parts[1])
    body = parts[2].lstrip("\n")
    data: dict[str, Any] = {
        "id": fm["id"],
        "type": fm["type"],
        "title": fm["title"],
        "project": fm.get("project_id") or fm.get("project"),
        "status": fm["status"],
        "trust_tier": fm.get("trust_tier", 3),
        "content": {
            "summary": fm.get("summary") or body[:200],
            "body": body if body.strip() else None,
            "body_format": "markdown",
        },
        "metadata": {
            "schema_version": fm.get("schema_version", "1.0"),
            "created_at": fm.get("created_at"),
            "updated_at": fm.get("updated_at"),
            "tags": fm.get("tags") or [],
        },
    }
    if fm.get("authority"):
        data["authority"] = fm["authority"]
    if fm.get("verification"):
        data["verification"] = fm["verification"]
    if fm.get("scope"):
        data["scope"] = fm["scope"]
    if fm.get("relationships_json"):
        raw = fm["relationships_json"]
        data["relationships"] = json.loads(raw) if isinstance(raw, str) else raw
    elif fm.get("relationship_ids"):
        data["relationships"] = fm["relationship_ids"]
    if fm.get("evidence_json"):
        raw = fm["evidence_json"]
        data["evidence"] = json.loads(raw) if isinstance(raw, str) else raw
    elif fm.get("evidence_refs"):
        data["evidence"] = fm["evidence_refs"]
    return KnowledgeRecord.from_dict(data)


@dataclass
class ExportResult:
    export_dir: Path
    entity_count: int
    relationship_count: int
    evidence_count: int
    source_count: int
    manifest: dict[str, Any]


def export_canonical(
    store: KnowledgeStore,
    export_dir: str | Path,
    *,
    project: Optional[str] = None,
) -> ExportResult:
    root = Path(export_dir)
    entities_dir = root / "entities"
    relations_dir = root / "relations"
    evidence_dir = root / "evidence"
    sources_dir = root / "sources"
    for d in (entities_dir, relations_dir, evidence_dir, sources_dir):
        d.mkdir(parents=True, exist_ok=True)

    records = store.list(project=project, limit=10000)
    rel_count = 0
    ev_count = 0
    sources: dict[str, dict[str, Any]] = {}
    rel_lines: list[str] = []
    ev_lines: list[str] = []

    for rec in records:
        type_dir = entities_dir / rec.type.value
        type_dir.mkdir(parents=True, exist_ok=True)
        (type_dir / f"{rec.id}.md").write_text(render_markdown_record(rec), encoding="utf-8")

        for r in rec.relationships:
            rel_count += 1
            rel_lines.append(
                json.dumps(
                    {
                        "source_id": rec.id,
                        "target_id": r.target,
                        "type": r.type.value if hasattr(r.type, "value") else r.type,
                        "note": r.note,
                        "status": "ACCEPTED",
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                )
            )

        for idx, e in enumerate(rec.evidence):
            ev_count += 1
            evid = f"EVD-{rec.id}-{idx+1:02d}"
            ev_lines.append(
                json.dumps(
                    {
                        "id": evid,
                        "knowledge_ids": [rec.id],
                        "type": e.type.value if hasattr(e.type, "value") else e.type,
                        "reference": e.reference,
                        "description": e.description,
                        "relation": "SUPPORTS",
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                )
            )

        if rec.source:
            path = rec.source.get("path") or (rec.source.get("documents") or [{}])[0].get("path")
            if path:
                sid = "SRC-" + hashlib.sha256(path.encode()).hexdigest()[:8]
                sources[sid] = {
                    "id": sid,
                    "source_type": str(rec.source.get("kind", "GIT_FILE")).upper(),
                    "project_id": rec.project,
                    "path": path,
                    "revision": rec.source.get("revision"),
                    "repository": rec.source.get("repo"),
                }

    (relations_dir / "relations.jsonl").write_text(
        "\n".join(rel_lines) + ("\n" if rel_lines else ""), encoding="utf-8"
    )
    (evidence_dir / "evidence.jsonl").write_text(
        "\n".join(ev_lines) + ("\n" if ev_lines else ""), encoding="utf-8"
    )
    src_lines = [json.dumps(s, ensure_ascii=False, sort_keys=True) for s in sources.values()]
    (sources_dir / "sources.jsonl").write_text(
        "\n".join(src_lines) + ("\n" if src_lines else ""), encoding="utf-8"
    )

    manifest = {
        "schema_version": "1.0",
        "project_id": project or (records[0].project if records else None),
        "export_version": _utcnow(),
        "counts": {
            "entities": len(records),
            "relationships": rel_count,
            "evidence": ev_count,
            "sources": len(sources),
        },
        "hash_algorithm": "sha256",
        "generated_by": {"application": "SEKR", "version": "0.1.0"},
    }
    (root / "manifest.yaml").write_text(_to_yaml(manifest) + "\n", encoding="utf-8")

    return ExportResult(
        export_dir=root,
        entity_count=len(records),
        relationship_count=rel_count,
        evidence_count=ev_count,
        source_count=len(sources),
        manifest=manifest,
    )


def import_canonical(store: KnowledgeStore, export_dir: str | Path) -> int:
    root = Path(export_dir)
    entities_dir = root / "entities"
    if not entities_dir.is_dir():
        raise FileNotFoundError(f"entities/ not found under {root}")
    count = 0
    for md_path in sorted(entities_dir.rglob("*.md")):
        record = parse_markdown_record(md_path.read_text(encoding="utf-8"))
        store.upsert(record)
        count += 1
    return count
