# SEKR — Software Engineering Knowledge Refinery

**Version:** 0.1.0 (scaffolding)  
**Status:** Architecture implemented as minimal runnable core  
**Stage:** PoC foundation

SEKR extracts, governs, and publishes structured engineering knowledge.  
The **Canonical Knowledge Store** is the Single Source of Truth.  
External RAG platforms (WeKnora, RAGFlow, AnythingLLM, Onyx, …) are **replaceable consumption indexes**.

Design principles (see `docs/SEKR Architecture & PoC Specification.md`):

1. Knowledge Platform Agnostic  
2. Single Source of Truth  
3. Separation of Concerns  
4. Evidence First  
5. Incremental Synchronization (Outbox)  
6. Security by Design  
7. Replaceability  
8. Human Governance  

---

## Current status (what works today)

| Area | Status |
|------|--------|
| Canonical knowledge model (`core/knowledge`) | ✅ Models + status / trust-tier / relationships / evidence |
| SQLite Knowledge Store | ✅ Upsert / get / list / delete / relationships / outbox table |
| JSON Schemas | ✅ `schemas/knowledge.schema.json`, `publishing.schema.json` |
| Publishing contracts + File Adapter | ✅ Platform-agnostic payload + local file index for offline tests |
| Demo seed script | ✅ Sample ADR / Design / Impl / Test / Superseded / Candidate |
| Unit tests | ✅ Store CRUD, publishable filter, checksum stability |
| Real RAG adapters (WeKnora / RAGFlow / …) | ⏳ Not yet |
| MCP server | ⏳ Placeholder only |
| Auto extraction / governance UI | ⏳ Not yet |

---

## Quick start

Requirements: **Python 3.11+** (stdlib only for core path).

```bash
# Clone
git clone https://github.com/jelly-arch/SEKR.git
cd SEKR

# Run unit tests (optional: pip install pytest)
python -m pytest tests/unit -q

# Seed demo knowledge + publish Tier-1 records to file adapter
python -m scripts.demo_seed
```

Demo output will create:

- `poc/results/sekr_demo.db` — Canonical SQLite store  
- `poc/results/file_index/*.json` — Published documents (only Tier-1 publishable records)

---

## Directory layout

```
sekr/
  core/
    knowledge/          # Models + SQLite Canonical Store
    entities/
    relationships/
    evidence/
    provenance/
  publishing/
    contracts.py        # Adapter protocol + capabilities
    base.py
    adapters/
      file_adapter.py   # Local verification adapter
  retrieval/
  mcp/
  schemas/              # JSON Schema (knowledge + publishing)
  config/
    platforms.yaml
  ingestion/ extraction/ reconciliation/ synthesis/ governance/
  poc/
    dataset/ ground-truth/ results/
  tests/
  docs/
    SEKR Architecture & PoC Specification.md
  scripts/
    demo_seed.py
```

---

## Canonical knowledge model (minimal)

Every record has a **stable ID** owned by SEKR (e.g. `ADR-0042`).  
Platform-internal chunk/vector IDs must never become the primary key.

Key fields:

- `status`: PROPOSED → UNDER_REVIEW → ACCEPTED → IMPLEMENTED → VERIFIED  
  (also DEPRECATED / SUPERSEDED / REJECTED)
- `trust_tier`: 1 Authoritative · 2 Supporting · 3 Candidate  
- `evidence[]`, `relationships[]`, `source`, `checksum`

Default publication rule:

> Ordinary engineering Q&A retrieves **Tier 1 + ACCEPTED/IMPLEMENTED/VERIFIED** only.  
> Tier 2 / 3 require explicit expansion and must be labelled in answers.

---

## Publishing flow (Outbox)

```
Knowledge change
    → write Canonical Store
    → enqueue Publishing Event (same logical unit of work)
    → worker reads Outbox
    → Adapter.upsert_document / delete_document
    → verify + update sync state
```

The included **FileAdapter** implements the core capability set for offline testing:

- document upsert / delete  
- metadata filter  
- keyword search  
- collection isolation (directory)  
- incremental sync (file overwrite by stable `document_id`)

---

## Next steps (recommended order)

1. Expand sample dataset toward the 60-record PoC target (`poc/dataset/`).  
2. Implement Outbox worker + retry / dead-letter.  
3. Add one real platform Adapter (start with the easiest API among WeKnora / RAGFlow / AnythingLLM).  
4. Read-only MCP tools: `search_knowledge`, `get_knowledge`, `get_related_knowledge`, `get_knowledge_evidence`.  
5. Tier-3 candidate generation from git diffs / docs (human Accept only).

---

## License

MIT (proposed). Confirm before public release.
