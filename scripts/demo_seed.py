#!/usr/bin/env python3
"""Seed sample knowledge records and exercise Canonical Store + File Adapter.

Usage (from repo root):
    python -m scripts.demo_seed
"""

from __future__ import annotations

import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.knowledge import (
    Evidence,
    EvidenceType,
    KnowledgeContent,
    KnowledgeRecord,
    KnowledgeStatus,
    KnowledgeStore,
    KnowledgeType,
    RelationType,
    Relationship,
    Scope,
    TrustTier,
)
from publishing.adapters.file_adapter import FileAdapter
from publishing.contracts import SearchQuery


def build_samples() -> list[KnowledgeRecord]:
    adr = KnowledgeRecord(
        id="ADR-0042",
        type=KnowledgeType.ADR,
        title="H3C Configuration Transaction Strategy",
        project="network-automation",
        status=KnowledgeStatus.ACCEPTED,
        trust_tier=TrustTier.AUTHORITATIVE,
        content=KnowledgeContent(
            summary=(
                "H3C provisioning uses command-level error handling "
                "with configuration commit delay as rollback protection."
            ),
            body=(
                "## Decision\n\n"
                "Use command-level error handling combined with a commit delay "
                "window to allow rollback before the configuration becomes permanent.\n\n"
                "## Consequences\n\n"
                "- Rollback is possible within the delay window.\n"
                "- Operators must not treat 'command accepted' as 'committed'."
            ),
        ),
        scope=Scope(system="hsn-provisioning", subsystem="h3c-cli"),
        source={
            "documents": [
                {
                    "path": "docs/Solution-H3CTransaction-202610151600.md",
                    "section": "T3",
                    "revision": "abc123",
                }
            ]
        },
        evidence=[
            Evidence(
                type=EvidenceType.TEST_RESULT,
                reference="tests/h3c/transaction-rollback",
                description="Rollback verified within commit delay window",
            )
        ],
        relationships=[
            Relationship(type=RelationType.CONSTRAINS, target="DES-0018"),
            Relationship(type=RelationType.IMPLEMENTED_BY, target="IMP-0024"),
            Relationship(type=RelationType.VERIFIED_BY, target="TST-0031"),
        ],
        metadata={"tags": ["h3c", "transaction", "rollback"]},
    )

    design = KnowledgeRecord(
        id="DES-0018",
        type=KnowledgeType.DESIGN,
        title="H3C CLI Error Handling Design",
        project="network-automation",
        status=KnowledgeStatus.ACCEPTED,
        trust_tier=TrustTier.AUTHORITATIVE,
        content=KnowledgeContent(
            summary="Design for command-level error classification and retry policy on H3C CLI.",
            body="Detailed design notes for error taxonomy and retry backoff.",
        ),
        scope=Scope(system="hsn-provisioning", subsystem="h3c-cli"),
        relationships=[
            Relationship(type=RelationType.CONSTRAINS, target="IMP-0024"),
        ],
        metadata={"tags": ["h3c", "error-handling"]},
    )

    impl = KnowledgeRecord(
        id="IMP-0024",
        type=KnowledgeType.IMPLEMENTATION,
        title="H3C Transaction Executor",
        project="network-automation",
        status=KnowledgeStatus.IMPLEMENTED,
        trust_tier=TrustTier.AUTHORITATIVE,
        content=KnowledgeContent(
            summary="Implementation module that applies H3C config with commit delay.",
            body="Source lives under provisioning/h3c/transaction.py",
        ),
        scope=Scope(system="hsn-provisioning", subsystem="h3c-cli", module="transaction"),
        source={
            "documents": [
                {"path": "src/provisioning/h3c/transaction.py", "revision": "def456"}
            ]
        },
        relationships=[
            Relationship(type=RelationType.VERIFIED_BY, target="TST-0031"),
        ],
        metadata={"tags": ["h3c", "implementation"]},
    )

    test = KnowledgeRecord(
        id="TST-0031",
        type=KnowledgeType.TEST,
        title="H3C Transaction Rollback Test",
        project="network-automation",
        status=KnowledgeStatus.VERIFIED,
        trust_tier=TrustTier.AUTHORITATIVE,
        content=KnowledgeContent(
            summary="Automated test verifying rollback within commit delay window.",
        ),
        evidence=[
            Evidence(
                type=EvidenceType.TEST_RESULT,
                reference="tests/h3c/transaction-rollback",
                description="Passed on 2026-10-20",
            )
        ],
        metadata={"tags": ["h3c", "test"]},
    )

    old_adr = KnowledgeRecord(
        id="ADR-0010",
        type=KnowledgeType.ADR,
        title="Legacy H3C Full-Session Rollback",
        project="network-automation",
        status=KnowledgeStatus.SUPERSEDED,
        trust_tier=TrustTier.SUPPORTING,
        content=KnowledgeContent(
            summary="Previous approach used full session rollback; superseded by ADR-0042.",
        ),
        lifecycle={
            "state": "SUPERSEDED",
            "effective_from": "2025-06-01",
            "effective_to": "2026-10-15",
            "superseded_by": "ADR-0042",
        },
        relationships=[
            Relationship(type=RelationType.SUPERSEDED_BY, target="ADR-0042"),
        ],
        metadata={"tags": ["h3c", "legacy"]},
    )

    candidate = KnowledgeRecord(
        id="ADR-0099",
        type=KnowledgeType.ADR,
        title="Experimental Juniper Commit Confirmed Alternative",
        project="network-automation",
        status=KnowledgeStatus.PROPOSED,
        trust_tier=TrustTier.CANDIDATE,
        content=KnowledgeContent(
            summary="LLM-extracted candidate; not yet reviewed.",
        ),
        metadata={"tags": ["juniper", "candidate"]},
    )

    return [adr, design, impl, test, old_adr, candidate]


def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="sekr_"))
    db_path = tmp / "sekr_demo.db"
    index_path = tmp / "file_index"
    print(f"(demo data dir: {tmp})")

    store = KnowledgeStore(db_path=db_path)
    adapter = FileAdapter(root=index_path)
    adapter.connect()

    print(f"Canonical DB : {db_path}")
    print(f"File index   : {index_path}")
    print()

    for rec in build_samples():
        stored = store.upsert(rec)
        print(f"Upserted {stored.id}  status={stored.status.value}  tier={int(stored.trust_tier)}")

        event_id = str(uuid.uuid4())
        store.enqueue_event(
            event_id=event_id,
            knowledge_id=stored.id,
            event_type="KNOWLEDGE_UPDATED",
            checksum=stored.compute_checksum(),
            target_platform="file",
            payload=stored.to_publishing_document(),
        )

        if stored.is_publishable():
            doc = stored.to_publishing_document()
            adapter.upsert_document(doc)
            print(f"  -> published to file adapter (checksum={doc['checksum'][:18]}...)")
        else:
            print("  -> skipped publish (not Tier-1 publishable)")

    print()
    print("--- Publishable records (Tier 1 + ACCEPTED/IMPLEMENTED/VERIFIED) ---")
    for r in store.list_publishable(project="network-automation"):
        print(f"  {r.id}: {r.title}")

    print()
    print("--- Relationships from ADR-0042 ---")
    for rel in store.get_related("ADR-0042"):
        print(f"  {rel['type']} -> {rel['target']}")

    print()
    print("--- File adapter search: 'rollback' (tier=1 only) ---")
    resp = adapter.search(
        SearchQuery(
            query="rollback",
            filters={"trust_tier": [1], "status": ["ACCEPTED", "IMPLEMENTED", "VERIFIED"]},
            limit=5,
        )
    )
    for item in resp.results:
        print(f"  {item.knowledge_id}: {item.title} (score={item.score})")

    print()
    print("Demo complete.")


if __name__ == "__main__":
    main()
