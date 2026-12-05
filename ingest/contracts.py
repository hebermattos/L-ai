"""Internal types that retain existing SQLite values and public result strings."""

from typing import Literal, Protocol, TypedDict

from .web import SourceRejected

IngestStatus = Literal["uploaded", "updating", "ready"]
IngestResult = Literal[
    "UNCHANGED", "RECOVERED", "UPDATED", "DUPLICATE CONTENT", "IMPORTED"
]


class PageState(TypedDict):
    hash: str
    file_id: str
    status: IngestStatus


class StateStore(Protocol):
    def get(self, url: str, knowledge_id: str) -> PageState | None: ...
    def duplicate(self, digest: str, knowledge_id: str, except_url: str) -> object: ...
    def save(
        self,
        url: str,
        knowledge_id: str,
        digest: str,
        file_id: str,
        status: IngestStatus,
    ) -> None: ...


class RagClient(Protocol):
    collection_id: str

    def has_document(self, document_id: str) -> bool: ...
    def update_content(self, file_id: str, markdown: str) -> None: ...
    def upload(self, name: str, markdown: str, source: str) -> str: ...


CrawlItem = tuple[str, bytes | None, SourceRejected | None]


class SourceFetcher(Protocol):
    domains: set[str]

    def get(self, url: str) -> bytes: ...
    def get_resource(
        self, url: str, *, allowed_types: tuple[str, ...], max_bytes: int
    ) -> bytes: ...
