"""SQLite-backed Canonical Knowledge Store.

This is the Single Source of Truth. External RAG platforms only hold
derived indexes that can be rebuilt at any time.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Generator, Iterable, Optional

from core.knowledge.models import (
    KnowledgeRecord,
    KnowledgeStatus,
    PUBLISHABLE_STATUSES,
    TrustTier,
)


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS knowledge (
    id              TEXT PRIMARY KEY,
    type            TEXT NOT NULL,
    title           TEXT NOT NULL,
    project         TEXT NOT NULL,
    status          TEXT NOT NULL,
    trust_tier      INTEGER NOT NULL CHECK (trust_tier IN (1, 2, 3)),
    summary         TEXT NOT NULL,
    body            TEXT,
    body_format     TEXT NOT NULL DEFAULT 'markdown',
    scope_json      TEXT,
    lifecycle_json  TEXT,
    source_json     TEXT,
    metadata_json   TEXT NOT NULL,
    checksum        TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_knowledge_project ON knowledge(project);
CREATE INDEX IF NOT EXISTS idx_knowledge_status ON knowledge(status);
CREATE INDEX IF NOT EXISTS idx_knowledge_tier ON knowledge(trust_tier);
CREATE INDEX IF NOT EXISTS idx_knowledge_type ON knowledge(type);

CREATE TABLE IF NOT EXISTS evidence (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    knowledge_id    TEXT NOT NULL REFERENCES knowledge(id) ON DELETE CASCADE,
    type            TEXT NOT NULL,
    reference       TEXT NOT NULL,
    description     TEXT,
    verified_at     TEXT
);

CREATE INDEX IF NOT EXISTS idx_evidence_kid ON evidence(knowledge_id);

CREATE TABLE IF NOT EXISTS relationships (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    knowledge_id    TEXT NOT NULL REFERENCES knowledge(id) ON DELETE CASCADE,
    rel_type        TEXT NOT NULL,
    target_id       TEXT NOT NULL,
    note            TEXT,
    UNIQUE (knowledge_id, rel_type, target_id)
);

CREATE INDEX IF NOT EXISTS idx_rel_kid ON relationships(knowledge_id);
CREATE INDEX IF NOT EXISTS idx_rel_target ON relationships(target_id);
CREATE INDEX IF NOT EXISTS idx_rel_type ON relationships(rel_type);

CREATE TABLE IF NOT EXISTS publishing_events (
    event_id            TEXT PRIMARY KEY,
    knowledge_id        TEXT NOT NULL,
    event_type          TEXT NOT NULL,
    knowledge_revision  TEXT,
    checksum            TEXT,
    target_platform     TEXT,
    payload_json        TEXT,
    status              TEXT NOT NULL DEFAULT 'PENDING',
    retry_count         INTEGER NOT NULL DEFAULT 0,
    last_error          TEXT,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_pub_status ON publishing_events(status);
CREATE INDEX IF NOT EXISTS idx_pub_kid ON publishing_events(knowledge_id);

CREATE TABLE IF NOT EXISTS platform_sync_state (
    knowledge_id    TEXT NOT NULL,
    platform        TEXT NOT NULL,
    last_checksum   TEXT,
    last_status     TEXT,
    last_synced_at  TEXT,
    platform_ref    TEXT,
    PRIMARY KEY (knowledge_id, platform)
);
"""


class KnowledgeStore:
    """Minimal CRUD + relationship + outbox store for canonical knowledge."""

    def __init__(self, db_path: str | Path = "sekr.db") -> None:
        self.db_path = Path(db_path)
        self._init_db()

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        statements = [s.strip() for s in SCHEMA_SQL.split(";") if s.strip()]
        conn = sqlite3.connect(str(self.db_path))
        try:
            for stmt in statements:
                conn.execute(stmt)
            conn.commit()
        finally:
            conn.close()

    @contextmanager
    def _conn(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def upsert(self, record: KnowledgeRecord) -> KnowledgeRecord:
        data = record.to_dict()
        checksum = data["metadata"].get("checksum") or record.compute_checksum()
        created_at = data["metadata"].get("created_at")
        updated_at = data["metadata"].get("updated_at")

        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO knowledge (
                    id, type, title, project, status, trust_tier,
                    summary, body, body_format,
                    scope_json, lifecycle_json, source_json, metadata_json,
                    checksum, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    type=excluded.type,
                    title=excluded.title,
                    project=excluded.project,
                    status=excluded.status,
                    trust_tier=excluded.trust_tier,
                    summary=excluded.summary,
                    body=excluded.body,
                    body_format=excluded.body_format,
                    scope_json=excluded.scope_json,
                    lifecycle_json=excluded.lifecycle_json,
                    source_json=excluded.source_json,
                    metadata_json=excluded.metadata_json,
                    checksum=excluded.checksum,
                    updated_at=excluded.updated_at
                """,
                (
                    record.id,
                    record.type.value,
                    record.title,
                    record.project,
                    record.status.value,
                    int(record.trust_tier),
                    record.content.summary,
                    record.content.body,
                    record.content.body_format,
                    json.dumps(data.get("scope")) if data.get("scope") else None,
                    json.dumps(data.get("lifecycle")) if data.get("lifecycle") else None,
                    json.dumps(data.get("source")) if data.get("source") else None,
                    json.dumps(data["metadata"]),
                    checksum,
                    created_at,
                    updated_at,
                ),
            )

            conn.execute("DELETE FROM evidence WHERE knowledge_id = ?", (record.id,))
            for e in record.evidence:
                conn.execute(
                    """
                    INSERT INTO evidence (knowledge_id, type, reference, description, verified_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        record.id,
                        e.type.value if hasattr(e.type, "value") else e.type,
                        e.reference,
                        e.description,
                        e.verified_at,
                    ),
                )

            conn.execute("DELETE FROM relationships WHERE knowledge_id = ?", (record.id,))
            for r in record.relationships:
                conn.execute(
                    """
                    INSERT INTO relationships (knowledge_id, rel_type, target_id, note)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        record.id,
                        r.type.value if hasattr(r.type, "value") else r.type,
                        r.target,
                        r.note,
                    ),
                )

        return self.get(record.id)  # type: ignore[return-value]

    def get(self, knowledge_id: str) -> Optional[KnowledgeRecord]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM knowledge WHERE id = ?", (knowledge_id,)
            ).fetchone()
            if not row:
                return None
            return self._row_to_record(conn, row)

    def delete(self, knowledge_id: str) -> bool:
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM knowledge WHERE id = ?", (knowledge_id,))
            return cur.rowcount > 0

    def list(
        self,
        project: Optional[str] = None,
        status: Optional[Iterable[str]] = None,
        trust_tier: Optional[Iterable[int]] = None,
        knowledge_type: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[KnowledgeRecord]:
        clauses: list[str] = []
        params: list[Any] = []

        if project:
            clauses.append("project = ?")
            params.append(project)
        if status:
            placeholders = ",".join("?" * len(list(status)))
            clauses.append(f"status IN ({placeholders})")
            params.extend(list(status))
        if trust_tier:
            placeholders = ",".join("?" * len(list(trust_tier)))
            clauses.append(f"trust_tier IN ({placeholders})")
            params.extend(list(trust_tier))
        if knowledge_type:
            clauses.append("type = ?")
            params.append(knowledge_type)

        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT * FROM knowledge{where} ORDER BY updated_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        with self._conn() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_record(conn, r) for r in rows]

    def list_publishable(
        self, project: Optional[str] = None, limit: int = 1000
    ) -> list[KnowledgeRecord]:
        statuses = [s.value for s in PUBLISHABLE_STATUSES]
        return self.list(
            project=project,
            status=statuses,
            trust_tier=[TrustTier.AUTHORITATIVE.value],
            limit=limit,
        )

    def get_related(
        self, knowledge_id: str, rel_types: Optional[Iterable[str]] = None
    ) -> list[dict[str, Any]]:
        with self._conn() as conn:
            if rel_types:
                placeholders = ",".join("?" * len(list(rel_types)))
                rows = conn.execute(
                    f"""
                    SELECT rel_type, target_id, note
                    FROM relationships
                    WHERE knowledge_id = ? AND rel_type IN ({placeholders})
                    """,
                    (knowledge_id, *list(rel_types)),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT rel_type, target_id, note
                    FROM relationships
                    WHERE knowledge_id = ?
                    """,
                    (knowledge_id,),
                ).fetchall()
            return [
                {"type": r["rel_type"], "target": r["target_id"], "note": r["note"]}
                for r in rows
            ]

    def get_incoming(
        self, knowledge_id: str, rel_types: Optional[Iterable[str]] = None
    ) -> list[dict[str, Any]]:
        with self._conn() as conn:
            if rel_types:
                placeholders = ",".join("?" * len(list(rel_types)))
                rows = conn.execute(
                    f"""
                    SELECT knowledge_id, rel_type, note
                    FROM relationships
                    WHERE target_id = ? AND rel_type IN ({placeholders})
                    """,
                    (knowledge_id, *list(rel_types)),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT knowledge_id, rel_type, note
                    FROM relationships
                    WHERE target_id = ?
                    """,
                    (knowledge_id,),
                ).fetchall()
            return [
                {"source": r["knowledge_id"], "type": r["rel_type"], "note": r["note"]}
                for r in rows
            ]

    def _row_to_record(self, conn: sqlite3.Connection, row: sqlite3.Row) -> KnowledgeRecord:
        evidence_rows = conn.execute(
            "SELECT type, reference, description, verified_at FROM evidence WHERE knowledge_id = ?",
            (row["id"],),
        ).fetchall()
        rel_rows = conn.execute(
            "SELECT rel_type, target_id, note FROM relationships WHERE knowledge_id = ?",
            (row["id"],),
        ).fetchall()

        data: dict[str, Any] = {
            "id": row["id"],
            "type": row["type"],
            "title": row["title"],
            "project": row["project"],
            "status": row["status"],
            "trust_tier": row["trust_tier"],
            "content": {
                "summary": row["summary"],
                "body": row["body"],
                "body_format": row["body_format"] or "markdown",
            },
            "scope": json.loads(row["scope_json"]) if row["scope_json"] else None,
            "lifecycle": json.loads(row["lifecycle_json"]) if row["lifecycle_json"] else None,
            "source": json.loads(row["source_json"]) if row["source_json"] else None,
            "metadata": json.loads(row["metadata_json"]) if row["metadata_json"] else {},
            "evidence": [
                {
                    "type": e["type"],
                    "reference": e["reference"],
                    "description": e["description"],
                    "verified_at": e["verified_at"],
                }
                for e in evidence_rows
            ],
            "relationships": [
                {"type": r["rel_type"], "target": r["target_id"], "note": r["note"]}
                for r in rel_rows
            ],
        }
        return KnowledgeRecord.from_dict(data)

    def enqueue_event(
        self,
        event_id: str,
        knowledge_id: str,
        event_type: str,
        checksum: Optional[str] = None,
        target_platform: Optional[str] = None,
        payload: Optional[dict[str, Any]] = None,
        knowledge_revision: Optional[str] = None,
    ) -> None:
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO publishing_events (
                    event_id, knowledge_id, event_type, knowledge_revision,
                    checksum, target_platform, payload_json, status,
                    retry_count, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDING', 0, ?, ?)
                ON CONFLICT(event_id) DO NOTHING
                """,
                (
                    event_id,
                    knowledge_id,
                    event_type,
                    knowledge_revision,
                    checksum,
                    target_platform,
                    json.dumps(payload) if payload else None,
                    now,
                    now,
                ),
            )

    def list_pending_events(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT * FROM publishing_events
                WHERE status IN ('PENDING', 'RETRY')
                ORDER BY created_at ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def mark_event_status(
        self,
        event_id: str,
        status: str,
        *,
        last_error: str | None = None,
        increment_retry: bool = False,
        expected_statuses: tuple[str, ...] | None = None,
    ) -> bool:
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        with self._conn() as conn:
            if expected_statuses:
                placeholders = ",".join("?" * len(expected_statuses))
                row = conn.execute(
                    f"SELECT status FROM publishing_events WHERE event_id = ? AND status IN ({placeholders})",
                    (event_id, *expected_statuses),
                ).fetchone()
                if not row:
                    return False
            if increment_retry:
                conn.execute(
                    """
                    UPDATE publishing_events
                    SET status = ?, last_error = ?, retry_count = retry_count + 1, updated_at = ?
                    WHERE event_id = ?
                    """,
                    (status, last_error, now, event_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE publishing_events
                    SET status = ?, last_error = COALESCE(?, last_error), updated_at = ?
                    WHERE event_id = ?
                    """,
                    (status, last_error, now, event_id),
                )
            return True

    def list_events_by_status(self, status: str, limit: int = 50) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT * FROM publishing_events
                WHERE status = ?
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (status, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def reset_event(self, event_id: str, status: str = "PENDING") -> bool:
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        with self._conn() as conn:
            cur = conn.execute(
                """
                UPDATE publishing_events
                SET status = ?, retry_count = 0, last_error = NULL, updated_at = ?
                WHERE event_id = ?
                """,
                (status, now, event_id),
            )
            return cur.rowcount > 0

    def get_platform_sync_state(self, knowledge_id: str, platform: str) -> dict | None:
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT * FROM platform_sync_state
                WHERE knowledge_id = ? AND platform = ?
                """,
                (knowledge_id, platform),
            ).fetchone()
            return dict(row) if row else None

    def upsert_platform_sync_state(
        self,
        knowledge_id: str,
        platform: str,
        last_checksum: str | None,
        last_status: str,
        last_synced_at: str,
        platform_ref: str | None = None,
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO platform_sync_state (
                    knowledge_id, platform, last_checksum, last_status, last_synced_at, platform_ref
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(knowledge_id, platform) DO UPDATE SET
                    last_checksum = excluded.last_checksum,
                    last_status = excluded.last_status,
                    last_synced_at = excluded.last_synced_at,
                    platform_ref = excluded.platform_ref
                """,
                (knowledge_id, platform, last_checksum, last_status, last_synced_at, platform_ref),
            )
