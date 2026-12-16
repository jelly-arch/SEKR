"""Canonical knowledge model for SEKR.

Single Source of Truth types: stable IDs, lifecycle status, trust tiers,
evidence, relationships, and publishing projection.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum, IntEnum
from typing import Any, Optional


class KnowledgeType(str, Enum):
    ADR = "ADR"
    REQUIREMENT = "REQUIREMENT"
    DESIGN = "DESIGN"
    IMPLEMENTATION = "IMPLEMENTATION"
    TEST = "TEST"
    INTERFACE = "INTERFACE"
    DECISION = "DECISION"
    OTHER = "OTHER"


class KnowledgeStatus(str, Enum):
    PROPOSED = "PROPOSED"
    UNDER_REVIEW = "UNDER_REVIEW"
    ACCEPTED = "ACCEPTED"
    IMPLEMENTED = "IMPLEMENTED"
    VERIFIED = "VERIFIED"
    DEPRECATED = "DEPRECATED"
    SUPERSEDED = "SUPERSEDED"
    REJECTED = "REJECTED"


PUBLISHABLE_STATUSES = {
    KnowledgeStatus.ACCEPTED,
    KnowledgeStatus.IMPLEMENTED,
    KnowledgeStatus.VERIFIED,
}


class TrustTier(IntEnum):
    AUTHORITATIVE = 1
    SUPPORTING = 2
    CANDIDATE = 3


class RelationType(str, Enum):
    CONSTRAINS = "constrains"
    CONSTRAINED_BY = "constrained_by"
    IMPLEMENTS = "implements"
    IMPLEMENTED_BY = "implemented_by"
    VERIFIES = "verifies"
    VERIFIED_BY = "verified_by"
    DEPENDS_ON = "depends_on"
    SUPERSEDES = "supersedes"
    SUPERSEDED_BY = "superseded_by"
    RELATED_TO = "related_to"
    DERIVED_FROM = "derived_from"
    CONFLICTS_WITH = "conflicts_with"
    SATISFIES = "satisfies"
    SATISFIED_BY = "satisfied_by"


class EvidenceType(str, Enum):
    TEST_RESULT = "TEST_RESULT"
    CODE_REF = "CODE_REF"
    DOCUMENT = "DOCUMENT"
    REVIEW = "REVIEW"
    METRIC = "METRIC"
    OTHER = "OTHER"


_EVIDENCE_ALIASES = {
    "document": EvidenceType.DOCUMENT,
    "doc": EvidenceType.DOCUMENT,
    "code": EvidenceType.CODE_REF,
    "code_ref": EvidenceType.CODE_REF,
    "test": EvidenceType.TEST_RESULT,
    "test_result": EvidenceType.TEST_RESULT,
    "meeting": EvidenceType.REVIEW,
    "review": EvidenceType.REVIEW,
    "metric": EvidenceType.METRIC,
}


def parse_evidence_type(value: str | EvidenceType) -> EvidenceType:
    if isinstance(value, EvidenceType):
        return value
    key = str(value).strip()
    try:
        return EvidenceType(key)
    except ValueError:
        pass
    alias = _EVIDENCE_ALIASES.get(key.lower())
    if alias is not None:
        return alias
    return EvidenceType.OTHER


def _utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class Scope:
    system: Optional[str] = None
    subsystem: Optional[str] = None
    module: Optional[str] = None
    component: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class SourceDocument:
    path: str
    section: Optional[str] = None
    revision: Optional[str] = None
    url: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class Evidence:
    type: EvidenceType
    reference: str
    description: Optional[str] = None
    verified_at: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        d = {
            "type": self.type.value if isinstance(self.type, Enum) else self.type,
            "reference": self.reference,
        }
        if self.description:
            d["description"] = self.description
        if self.verified_at:
            d["verified_at"] = self.verified_at
        return d


@dataclass
class Relationship:
    type: RelationType
    target: str
    note: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        d = {
            "type": self.type.value if isinstance(self.type, Enum) else self.type,
            "target": self.target,
        }
        if self.note:
            d["note"] = self.note
        return d


@dataclass
class KnowledgeContent:
    summary: str
    body: Optional[str] = None
    body_format: str = "markdown"


@dataclass
class KnowledgeRecord:
    id: str
    type: KnowledgeType
    title: str
    project: str
    status: KnowledgeStatus
    trust_tier: TrustTier
    content: KnowledgeContent
    scope: Optional[Scope] = None
    lifecycle: Optional[dict[str, Any]] = None
    source: Optional[dict[str, Any]] = None
    evidence: list[Evidence] = field(default_factory=list)
    relationships: list[Relationship] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        now = _utcnow()
        self.metadata.setdefault("schema_version", "1.0")
        self.metadata.setdefault("created_at", now)
        self.metadata["updated_at"] = now
        if "checksum" not in self.metadata:
            self.metadata["checksum"] = self.compute_checksum()

    def compute_checksum(self) -> str:
        payload = {
            "id": self.id,
            "type": self.type.value,
            "title": self.title,
            "project": self.project,
            "status": self.status.value,
            "trust_tier": int(self.trust_tier),
            "summary": self.content.summary,
            "body": self.content.body,
        }
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type.value,
            "title": self.title,
            "project": self.project,
            "status": self.status.value,
            "trust_tier": int(self.trust_tier),
            "content": {
                "summary": self.content.summary,
                "body": self.content.body,
                "body_format": self.content.body_format,
            },
            "scope": self.scope.to_dict() if self.scope else None,
            "lifecycle": self.lifecycle,
            "source": self.source,
            "evidence": [e.to_dict() for e in self.evidence],
            "relationships": [r.to_dict() for r in self.relationships],
            "metadata": dict(self.metadata),
        }

    def to_publishing_document(self) -> dict[str, Any]:
        body = self.content.body or self.content.summary
        meta = {
            "schema_version": self.metadata.get("schema_version", "1.0"),
            "updated_at": self.metadata.get("updated_at"),
        }
        if self.source and isinstance(self.source, dict):
            if self.source.get("path"):
                meta["source_path"] = self.source.get("path")
            docs = self.source.get("documents")
            if docs:
                first = docs[0]
                meta["source_path"] = first.get("path")
                meta["source_revision"] = first.get("revision")
        if self.scope:
            if self.scope.system:
                meta["system"] = self.scope.system
            if self.scope.subsystem:
                meta["subsystem"] = self.scope.subsystem
        if self.metadata.get("tags"):
            meta["tags"] = self.metadata["tags"]

        return {
            "document_id": self.id,
            "knowledge_type": self.type.value,
            "project_id": self.project,
            "title": self.title,
            "status": self.status.value,
            "trust_tier": int(self.trust_tier),
            "content": body,
            "metadata": meta,
            "relationships": [r.to_dict() for r in self.relationships],
            "checksum": self.compute_checksum(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "KnowledgeRecord":
        content_data = data.get("content") or {}
        content = KnowledgeContent(
            summary=content_data.get("summary", ""),
            body=content_data.get("body"),
            body_format=content_data.get("body_format", "markdown"),
        )
        scope = None
        if data.get("scope"):
            raw_scope = data["scope"]

            def _one(key: str, plural: str):
                if raw_scope.get(key):
                    return raw_scope.get(key)
                vals = raw_scope.get(plural)
                if isinstance(vals, list) and vals:
                    return str(vals[0])
                return None

            scope = Scope(
                system=_one("system", "systems"),
                subsystem=_one("subsystem", "subsystems"),
                module=_one("module", "modules"),
                component=_one("component", "components"),
            )

        evidence = []
        for e in data.get("evidence") or []:
            evidence.append(
                Evidence(
                    type=parse_evidence_type(e["type"]),
                    reference=e["reference"],
                    description=e.get("description"),
                    verified_at=e.get("verified_at"),
                )
            )

        relationships = []
        for r in data.get("relationships") or []:
            relationships.append(
                Relationship(
                    type=RelationType(r["type"]),
                    target=r["target"],
                    note=r.get("note"),
                )
            )

        return cls(
            id=data["id"],
            type=KnowledgeType(data["type"]),
            title=data["title"],
            project=data["project"],
            status=KnowledgeStatus(data["status"]),
            trust_tier=TrustTier(int(data.get("trust_tier", 3))),
            content=content,
            scope=scope,
            lifecycle=data.get("lifecycle"),
            source=data.get("source"),
            evidence=evidence,
            relationships=relationships,
            metadata=dict(data.get("metadata") or {}),
        )
