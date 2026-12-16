"""SyncEngine: drain Outbox and apply events to a KnowledgePlatformAdapter.

Idempotency rules:
- Upsert skipped when platform_sync_state.last_checksum == event.checksum
- Delete always attempted (adapter should be idempotent on missing ids)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from core.knowledge.store import KnowledgeStore
from publishing.contracts import KnowledgePlatformAdapter
from publishing.outbox import EventStatus, EventType, Outbox, PublishingEvent


def _utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class SyncResult:
    processed: int = 0
    succeeded: int = 0
    skipped: int = 0
    retried: int = 0
    dead: int = 0
    errors: list[str] = field(default_factory=list)


class SyncEngine:
    """Process outbox events against one adapter/platform."""

    def __init__(
        self,
        store: KnowledgeStore,
        adapter: KnowledgePlatformAdapter,
        *,
        platform_name: str = "default",
        max_retries: int = 5,
    ) -> None:
        self.store = store
        self.adapter = adapter
        self.platform_name = platform_name
        self.outbox = Outbox(store, max_retries=max_retries)

    def publish_record(self, record: Any, event_type: EventType = EventType.KNOWLEDGE_UPDATED) -> str:
        """Convenience: enqueue publish document for a KnowledgeRecord."""
        payload = record.to_publishing_document()
        return self.outbox.enqueue(
            knowledge_id=record.id,
            event_type=event_type,
            checksum=payload.get("checksum") or record.compute_checksum(),
            target_platform=self.platform_name,
            payload=payload,
        )

    def publish_delete(self, knowledge_id: str, checksum: Optional[str] = None) -> str:
        return self.outbox.enqueue(
            knowledge_id=knowledge_id,
            event_type=EventType.KNOWLEDGE_DELETED,
            checksum=checksum,
            target_platform=self.platform_name,
            payload={"document_id": knowledge_id},
        )

    def run_once(self, batch_size: int = 50) -> SyncResult:
        """Claim and process one batch of events."""
        result = SyncResult()
        events = self.outbox.claim_batch(limit=batch_size)
        for event in events:
            result.processed += 1
            try:
                skipped = self._apply(event)
                if skipped:
                    result.skipped += 1
                self.outbox.mark_success(event.event_id)
                result.succeeded += 1
            except Exception as exc:  # noqa: BLE001
                status = self.outbox.mark_failure(
                    event.event_id, str(exc), event.retry_count
                )
                msg = f"{event.event_id} {event.knowledge_id}: {exc}"
                result.errors.append(msg)
                if status == EventStatus.DEAD:
                    result.dead += 1
                else:
                    result.retried += 1
        return result

    def _apply(self, event: PublishingEvent) -> bool:
        """Apply one event. Returns True if skipped due to checksum match."""
        platform = event.target_platform or self.platform_name

        if event.event_type == EventType.KNOWLEDGE_DELETED.value:
            self.adapter.delete_document(event.knowledge_id)
            self.store.upsert_platform_sync_state(
                knowledge_id=event.knowledge_id,
                platform=platform,
                last_checksum=event.checksum,
                last_status="DELETED",
                last_synced_at=_utcnow(),
                platform_ref=None,
            )
            return False

        payload = event.payload
        if not payload:
            record = self.store.get(event.knowledge_id)
            if record is None:
                raise RuntimeError(f"knowledge {event.knowledge_id} not found for upsert")
            payload = record.to_publishing_document()

        checksum = event.checksum or payload.get("checksum")
        state = self.store.get_platform_sync_state(event.knowledge_id, platform)
        if (
            state
            and checksum
            and state.get("last_checksum") == checksum
            and state.get("last_status") == "UPSERTED"
        ):
            return True

        self.adapter.upsert_document(payload)
        self.store.upsert_platform_sync_state(
            knowledge_id=event.knowledge_id,
            platform=platform,
            last_checksum=checksum,
            last_status="UPSERTED",
            last_synced_at=_utcnow(),
            platform_ref=payload.get("document_id"),
        )
        return False
