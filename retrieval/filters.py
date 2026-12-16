"""Retrieval filter helpers — Evidence First, Tier-aware defaults."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from core.knowledge.models import PUBLISHABLE_STATUSES, KnowledgeStatus, TrustTier


@dataclass
class RetrievalFilters:
    """Default filters prefer authoritative, publishable knowledge."""

    project: Optional[str] = None
    trust_tiers: list[int] = field(default_factory=lambda: [TrustTier.AUTHORITATIVE.value])
    statuses: list[str] = field(
        default_factory=lambda: [s.value for s in PUBLISHABLE_STATUSES]
    )
    knowledge_types: Optional[list[str]] = None
    include_candidates: bool = False
    include_historical: bool = False

    def normalized(self) -> "RetrievalFilters":
        tiers = list(self.trust_tiers)
        statuses = list(self.statuses)
        if self.include_candidates and TrustTier.CANDIDATE.value not in tiers:
            tiers.append(TrustTier.CANDIDATE.value)
        if self.include_historical:
            for s in (KnowledgeStatus.SUPERSEDED.value, KnowledgeStatus.DEPRECATED.value):
                if s not in statuses:
                    statuses.append(s)
        return RetrievalFilters(
            project=self.project,
            trust_tiers=tiers,
            statuses=statuses,
            knowledge_types=self.knowledge_types,
            include_candidates=self.include_candidates,
            include_historical=self.include_historical,
        )

    def to_dict(self) -> dict[str, Any]:
        f = self.normalized()
        return {
            "project": f.project,
            "trust_tiers": f.trust_tiers,
            "statuses": f.statuses,
            "knowledge_types": f.knowledge_types,
            "include_candidates": f.include_candidates,
            "include_historical": f.include_historical,
        }


def matches_filters(
    *,
    status: str,
    trust_tier: int,
    knowledge_type: str,
    project: str,
    filters: RetrievalFilters,
) -> bool:
    f = filters.normalized()
    if f.project and project != f.project:
        return False
    if f.trust_tiers and trust_tier not in f.trust_tiers:
        return False
    if f.statuses and status not in f.statuses:
        return False
    if f.knowledge_types and knowledge_type not in f.knowledge_types:
        return False
    return True
