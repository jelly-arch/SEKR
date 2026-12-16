"""Transactional Outbox for knowledge publishing events.

Event lifecycle:
  PENDING -> PROCESSING -> SUCCESS
                      \\-> RETRY  (transient failure, retry_count < max)
                      \\-> DEAD   (exhausted retries or permanent failure)

Workers claim PENDING/RETRY events, process via SyncEngine, then mark outcome.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from core.knowledge.store import KnowledgeStore


class EventType(str, Enum):
    KNOWLEDGE_CREATED = "KNOWLEDGE_CREATED"
    KNOWLEDGE_UPDATED = "KNOWLEDGE_UPDATED"
    KNOWLEDGE_DELETED = "KNOWLEDGE_DELETED"


class EventStatus(str, Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    SUCCESS = "SUCCESS"
    RETRY = "RETRY"
    DEAD = "DEAD"


def _utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class PublishingEvent:
    event_id: str
    knowledge_id: str
    event_type: str
    status: str
    retry_count: int = 0
    checksum: Optional[str] = None
    target_platform: Optional[str] = None
    payload: Optional[dict[str, Any]] = None
    knowledge_revision: Optional[str] = None
    last_error: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "PublishingEvent":
        payload = None
        raw = row.get("payload_json")
        if raw:
            payload = json.loads(raw) if isinstance(raw, str) else raw
        return cls(
            event_id=row["event_id"],
            knowledge_id=row["knowledge_id"],
            event_type=row["event_type"],
            status=row["status"],
            retry_count=int(row.get("retry_count") or 0),
            checksum=row.get("checksum"),
            target_platform=row.get("target_platform"),
            payload=payload,
            knowledge_revision=row.get("knowledge_revision"),
            last_error=row.get("last_error"),
            created_at=row.get("created_at"),
            updated_at=row.get("updated_at"),
        )


class Outbox:
    """Outbox API over KnowledgeStore publishing_events table."""

    def __init__(self, store: KnowledgeStore, max_retries: int = 5) -> None:
        self.store = store
        self.max_retries = max_retries

    def enqueue(
        self,
        knowledge_id: str,
        event_type: EventType | str,
        *,
        checksum: Optional[str] = None,
        target_platform: Optional[str] = None,
        payload: Optional[dict[str, Any]] = None,
        knowledge_revision: Optional[str] = None,
        event_id: Optional[str] = None,
    ) -> str:
        """Enqueue a publishing event. Returns event_id (idempotent on event_id)."""
        eid = event_id or str(uuid.uuid4())
        et = event_type.value if isinstance(event_type, EventType) else event_type
        self.store.enqueue_event(
            event_id=eid,
            knowledge_id=knowledge_id,
            event_type=et,
            checksum=checksum,
            target_platform=target_platform,
            payload=payload,
            knowledge_revision=knowledge_revision,
        )
        return eid

    def claim_batch(self, limit: int = 50) -> list[PublishingEvent]:
        """Claim PENDING/RETRY events and mark them PROCESSING."""
        rows = self.store.list_pending_events(limit=limit)
        claimed: list[PublishingEvent] = []
        for row in rows:
            event = PublishingEvent.from_row(row)
            if self.store.mark_event_status(
                event.event_id,
                EventStatus.PROCESSING.value,
                expected_statuses=(EventStatus.PENDING.value, EventStatus.RETRY.value),
            ):
                event.status = EventStatus.PROCESSING.value
                claimed.append(event)
        return claimed

    def mark_success(self, event_id: str) -> None:
        self.store.mark_event_status(event_id, EventStatus.SUCCESS.value)

    def mark_failure(self, event_id: str, error: str, retry_count: int) -> EventStatus:
        """Mark RETRY or DEAD based on retry budget. Returns new status."""
        if retry_count + 1 >= self.max_retries:
            self.store.mark_event_status(
                event_id,
                EventStatus.DEAD.value,
                last_error=error,
                increment_retry=True,
            )
            return EventStatus.DEAD
        self.store.mark_event_status(
            event_id,
            EventStatus.RETRY.value,
            last_error=error,
            increment_retry=True,
        )
        return EventStatus.RETRY

    def list_dead(self, limit: int = 50) -> list[PublishingEvent]:
        rows = self.store.list_events_by_status(EventStatus.DEAD.value, limit=limit)
        return [PublishingEvent.from_row(r) for r in rows]

    def requeue_dead(self, event_id: str) -> bool:
        """Manual recovery: DEAD -> PENDING, reset retry_count."""
        return self.store.reset_event(event_id, EventStatus.PENDING.value)
