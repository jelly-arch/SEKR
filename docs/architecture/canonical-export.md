# Canonical Export Format (v1)

## Purpose

Git-friendly, platform-independent snapshot of the Canonical Knowledge Store.
RAG platforms only consume **projections** derived from this export or from the live Registry.

## Layout

```
knowledge/
  manifest.yaml
  entities/{TYPE}/{ID}.md
  relations/relations.jsonl
  evidence/evidence.jsonl
  sources/sources.jsonl
```

## Entity file

Markdown body with YAML frontmatter. Complex fields (`relationships_json`, `evidence_json`)
are JSON strings for reliable round-trip without a full YAML dependency.

## CLI

```bash
python -m scripts.export_canonical roundtrip
python -m scripts.export_canonical export --db sekr.db --out ./knowledge
python -m scripts.export_canonical import --db restored.db --from ./knowledge
```

## Design decisions (frozen)

1. Stable SEKR IDs — never derived from file path
2. Runtime Registry (SQLite) is write path; export is durable Git snapshot
3. Lifecycle / Authority / Verification are separate dimensions (Authority & Verification optional in v1)
4. Evidence is exportable as independent JSONL rows
5. External platforms receive Publication Projection only
