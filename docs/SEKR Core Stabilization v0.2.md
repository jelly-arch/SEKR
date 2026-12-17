# SEKR Core Stabilization v0.2

**Target base:** `main`  
**Baseline commit:** `74f76527a9a9e7b1a0b475649590ea889cd1c742`  
**Working branch:** `feat/core-stabilization-v0.2`  
**Status:** Implementation plan; phases are gated and must not be silently combined.

## 1. Objective and non-goals

Make the SQLite Canonical Knowledge Store the reliable source of truth: complete record round-trips, referential integrity, explicit lifecycle/audit semantics, atomic outbox writes, recoverable publication, and verifiable backup/restore.

Not in scope: new RAG vendor adapters, embeddings/vector search, autonomous extraction agents, governance UI, write-capable MCP tools, or a graph database. Existing read-only retrieval/MCP stays read-only.

## 2. Baseline facts (reviewed against main)

- Repository default branch is `main`; baseline is `74f76527a9a9e7b1a0b475649590ea889cd1c742`.
- No open pull requests were returned at planning time.
- No GitHub Actions workflow runs were returned; CI must be established before treating a green build as an acceptance signal.
- `KnowledgeRecord` already exposes authority, verification, lifecycle, source, evidence, relationships and metadata, but SQLite does not persist authority/verification independently.
- `KnowledgeStatus` currently mixes lifecycle with IMPLEMENTED/VERIFIED.
- Relationship targets are not foreign-key constrained.
- `upsert()` and `enqueue_event()` commit separately; outbox claim is select-then-update; PROCESSING leases/recovery are absent.
- Canonical export writes directly to its destination; import currently reads entity Markdown only.
- FileAdapter declares collection isolation although its document path/search do not isolate by collection; rebuild is a no-op.
- Retrieval currently mixes local keyword and external backend scores and `trace_path()` has no project filter.
- README describes MCP as a placeholder despite current `mcp/server.py` and `mcp/tools/knowledge.py` implementations.

## 3. Phase plan

### Phase 0 — Baseline and executable CI

**Files**
- Add `.github/workflows/tests.yml`.
- Update `README.md` status/commands only after CI is in place.
- Add this stabilization plan.

**Tests / checks**
- Python 3.11 and 3.12.
- `python -m compileall -q core publishing retrieval mcp scripts tests`
- `python -m pytest tests/unit -q`
- `python -m pytest -q`

**Acceptance**
- CI runs on pull requests and pushes to main.
- Existing tests pass unchanged before functional refactors.
- Baseline test count and runtime are recorded in the PR.

### Phase 1 — Canonical Store Integrity (P0)

**Files**
- `core/knowledge/models.py`
- `core/knowledge/store.py`
- `schemas/knowledge.schema.json`
- `tests/unit/test_knowledge_store.py`
- Add focused migration/round-trip tests under `tests/integration/`.

**Required changes**
1. Persist and restore every canonical field: authority, verification, lifecycle, source, scope, evidence, relationships and metadata. No field may silently disappear after `upsert → get`.
2. Add a versioned SQLite schema migration mechanism; do not rely on `CREATE TABLE IF NOT EXISTS` to evolve existing databases.
3. Define deterministic hashes:
   - content hash: semantic content fields only;
   - record hash: all canonical record fields except volatile audit timestamps;
   - publication hash: exact stable projection sent to an adapter.
   Document the field coverage and keep hash outputs stable across serialization order.
4. Enforce relationship target existence at write/import time. Relationship writes must be atomic with their source record. Reject dangling targets with a domain-level error; batch import must validate the complete batch before commit.
5. Preserve `created_at` on update; update `updated_at` once per successful mutation. Parse and serialize UTC timestamps consistently.
6. Fix iterable filter handling by materializing iterables once and validating empty collections/limits.

**Tests / acceptance**
- Full-field round-trip for nullable and populated values.
- Hash sensitivity matrix: each included field changes the expected hash; volatile timestamps do not change record hash.
- Unknown relationship target rejected and transaction leaves no partial rows.
- Relationship target deletion policy tested (blocked or explicit tombstone policy; no silent dangling edge).
- Existing database migration test from current schema to new schema with data preserved.
- Two consecutive reads return identical canonical data and hashes.

**Exit gate**
- No P0 integrity defect remains. No Phase 2 work starts while this gate is red.

### Phase 2 — Lifecycle, Tombstones and Audit (P1)

**Files**
- `core/knowledge/models.py`
- `core/knowledge/store.py`
- `schemas/knowledge.schema.json`
- Add `core/knowledge/lifecycle.py` only if state transitions cannot remain clear in the model/store.
- Add `tests/unit/test_lifecycle.py` and migration/integration tests.

**Required changes**
1. Separate dimensions:
   - Lifecycle: PROPOSED, UNDER_REVIEW, ACCEPTED, REJECTED, DEPRECATED, SUPERSEDED.
   - Authority: AUTHORITATIVE_REQUIREMENT, APPROVED_DESIGN, ACCEPTED_DECISION, APPROVED_CONTRACT, OBSERVED_IMPLEMENTATION, TEST_VERIFIED, REFERENCE, INFERRED.
   - Verification: NOT_CHECKED, SUPPORTED, VERIFIED, PARTIALLY_VERIFIED, CONTRADICTED, STALE.
   - Implementation state: NOT_IMPLEMENTED, IN_PROGRESS, IMPLEMENTED (separate field).
2. Add explicit transition validation. Illegal transitions fail without modifying the record.
3. Replace default physical deletion with tombstone creation and audit history. Retain a clearly named administrative purge only if required; it must not be used by normal workflows.
4. Enforce stable ID non-reuse after tombstoning.
5. Represent replacement as SUPERSEDED plus a supersedes relationship; validate target existence and prevent cycles where applicable.
6. Record actor, timestamp, action, entity ID, before/after record hashes and reason in append-only audit events.

**Tests / acceptance**
- Transition matrix includes valid and invalid transitions.
- Tombstone preserves identity/history and prevents ID reuse.
- Supersedes chain round-trip and cycle rejection.
- Audit event is committed atomically with each lifecycle mutation.
- Existing v0.1 statuses migrate deterministically; ambiguous IMPLEMENTED/VERIFIED records are not silently guessed and are reported for migration review.

### Phase 3 — Reliable Outbox (P1)

**Files**
- `core/knowledge/store.py`
- `publishing/outbox.py`
- `publishing/sync_engine.py`
- `tests/unit/test_outbox_sync.py`
- Add concurrency/recovery tests under `tests/integration/`.

**Required changes**
1. Add one transaction boundary such as `save_knowledge(record, event_type, targets)`; canonical row, evidence, relationships, audit event and outbox event commit or roll back together.
2. Claim events with one atomic SQL operation/transaction (conditional update / RETURNING where supported, or equivalent locked transaction); concurrent workers must never both own one live lease.
3. Add `claimed_at`, `lease_expires_at`, `attempt_count`, `next_attempt_at`, and worker/claim token as needed. Expired PROCESSING events become eligible for safe recovery.
4. Retry with bounded exponential backoff and jitter; distinguish retryable and permanent failures.
5. Make adapter operations idempotent by event ID + knowledge revision/checksum. Persist last error and attempt history.
6. Add DLQ listing, manual replay, and reconciliation for stuck/missed publication state.

**Tests / acceptance**
- Fault injection proves a failed outbox insert rolls back the knowledge write.
- Two workers racing on one batch produce disjoint claims.
- Simulated worker crash after claim is recovered after lease expiry.
- Retry schedule is bounded; permanent failures go directly to DEAD.
- Replay is idempotent; duplicate event delivery does not duplicate or corrupt adapter state.
- Existing sync and FileAdapter tests continue to pass.

### Phase 4 — Canonical Backup and Recovery (P1)

**Files**
- `core/knowledge/export.py`
- `core/knowledge/store.py` (transactional batch import API)
- `schemas/` (manifest schema)
- `tests/unit/test_canonical_export.py`
- Add `tests/integration/test_canonical_recovery.py`.

**Required changes**
1. Export entities, relationships, evidence, sources, tombstones and manifest as a complete snapshot.
2. Manifest includes format/schema version, project scope, generated time, record counts, relative file list, byte sizes and SHA-256 for every payload file.
3. Write to a sibling temporary directory; fsync where practical; atomically replace destination only after validation. Preserve previous export on failure.
4. Import verifies manifest, file hashes, counts, schema versions, duplicate IDs and relationship references before opening the write transaction.
5. Import all record components in one transaction; support explicit replace/merge mode. Never infer deletion merely because a record is absent from a partial export.
6. Reject unsupported future schema versions with an actionable error.

**Tests / acceptance**
- Full round-trip preserves all canonical fields, relations, evidence, source and tombstones.
- Corrupted file, missing file, bad hash, wrong count, dangling relationship and duplicate ID all fail before partial writes.
- Failed export leaves prior destination intact.
- Restore into an empty DB reproduces source record hashes and counts.
- Merge and replace semantics are separately tested and documented.

### Phase 5 — Retrieval, Adapter and MCP boundary hardening (P2)

**Files**
- `retrieval/service.py`
- `retrieval/result.py`
- `retrieval/filters.py`
- `publishing/adapters/file_adapter.py`
- `publishing/contracts.py`
- `mcp/tools/knowledge.py`
- `tests/unit/test_retrieval_mcp.py`
- Add adapter contract tests under `tests/contract/`.

**Required changes**
1. Project scope must be applied to exact get, related traversal and trace paths; no cross-project traversal unless explicitly authorized.
2. Return source/provenance and evidence references with retrieved items.
3. Do not compare unrelated local keyword and external vector scores as if calibrated. Preserve score source; use deterministic source-priority/deduplication or explicit per-backend ranking.
4. FileAdapter collection paths and search filters must enforce isolation; validate collection names against path traversal. Implement rebuild or report capability false.
5. Adapter capabilities must be proven by contract tests; remove unsupported true flags.
6. MCP remains read-only. Project scope and result limits must be explicit and validated.

**Tests / acceptance**
- Cross-project exact/related/trace attempts return no unauthorized records.
- Returned item includes evidence and source/provenance.
- External scores cannot reorder local results through direct numeric comparison.
- Collection A cannot read/delete/rebuild Collection B; traversal payloads are rejected.
- Capability flags match tested behavior.
- MCP exposes only approved read-only operations and respects scope.

## 4. Global acceptance checklist

- [ ] All six phases merged to main through reviewable PRs (Phase 0/1 may share a PR only if scope remains small).
- [ ] CI green on Python 3.11 and 3.12.
- [ ] Unit, integration and adapter contract suites green.
- [ ] Migration tested against a copy of a v0.1 database with representative data.
- [ ] Backup/restore drill completed and source/restore hashes match.
- [ ] No known dangling relationships, lost canonical fields, stuck outbox leases or cross-project retrieval paths.
- [ ] README accurately reflects implemented behavior and known limitations.
- [ ] Stabilization PRs closed; no unrelated feature work added.

## 5. Execution rules

- One phase per PR; do not broaden a PR to the next phase when a gate fails.
- Every PR lists exact changed files, migration impact, tests run and residual risks.
- Preserve backward compatibility through explicit schema/data migrations, not silent fallbacks.
- Do not claim a test passed unless it ran in CI or a reproducible local environment.
- No merge to `main` until required CI checks and review pass.
