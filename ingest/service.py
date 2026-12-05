"""Resumable ingestion workflow for the local RAG index."""
import hashlib

from .contracts import IngestResult, RagClient, StateStore

def ingest_page(state: StateStore, rag: RagClient, url: str, title: str,
                body: str, document: str, *, force: bool = False) -> IngestResult:
    collection_id = rag.collection_id
    digest = hashlib.sha256(body.encode('utf-8')).hexdigest()
    old = state.get(url, collection_id)

    if not force and old and old['hash'] == digest and old['status'] == 'ready':
        if rag.has_document(old['file_id']):
            return 'UNCHANGED'

    if old:
        if old['status'] == 'updating' and rag.has_document(old['file_id']):
            rag.update_content(old['file_id'], document)
            state.save(url, collection_id, digest, old['file_id'], 'ready')
            return 'UPDATED'
        if not force and old['hash'] == digest and rag.has_document(old['file_id']):
            state.save(url, collection_id, digest, old['file_id'], 'ready')
            return 'RECOVERED'
        if rag.has_document(old['file_id']):
            state.save(url, collection_id, digest, old['file_id'], 'updating')
            rag.update_content(old['file_id'], document)
            state.save(url, collection_id, digest, old['file_id'], 'ready')
            return 'UPDATED'

    if state.duplicate(digest, collection_id, except_url=url):
        return 'DUPLICATE CONTENT'

    filename = hashlib.sha256(url.encode('utf-8')).hexdigest()[:20] + '.md'
    file_id = rag.upload(filename, document, url)
    state.save(url, collection_id, digest, file_id, 'ready')
    return 'IMPORTED'
