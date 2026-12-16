"""Base adapter with safe defaults and capability reporting."""

from __future__ import annotations

from typing import Any, Optional

from publishing.contracts import (
    AdapterCapabilities,
    KnowledgePlatformAdapter,
    SearchQuery,
    SearchResponse,
)


class BaseAdapter:
    """Convenience base that adapters can subclass.

    Does not claim any capability until a concrete adapter overrides
    and proves them via tests.
    """

    name: str = "base"

    def __init__(self) -> None:
        self._connected = False

    def connect(self) -> None:
        self._connected = True

    def health_check(self) -> bool:
        return self._connected

    def capabilities(self) -> AdapterCapabilities:
        return AdapterCapabilities()

    def create_collection(self, collection: str) -> None:
        raise NotImplementedError(f"{self.name}: create_collection not implemented")

    def upsert_document(self, document: dict[str, Any]) -> None:
        raise NotImplementedError(f"{self.name}: upsert_document not implemented")

    def delete_document(self, document_id: str) -> None:
        raise NotImplementedError(f"{self.name}: delete_document not implemented")

    def get_document(self, document_id: str) -> Optional[dict[str, Any]]:
        raise NotImplementedError(f"{self.name}: get_document not implemented")

    def search(self, query: SearchQuery) -> SearchResponse:
        raise NotImplementedError(f"{self.name}: search not implemented")

    def rebuild_collection(self, collection: str) -> None:
        raise NotImplementedError(f"{self.name}: rebuild_collection not implemented")


# Type check helper
_ = KnowledgePlatformAdapter
