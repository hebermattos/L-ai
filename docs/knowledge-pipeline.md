# Knowledge pipeline and evaluation

Use this guide to evaluate and maintain a knowledge base after following the [import guide](advanced-import.md). For model and resource settings, see [model configuration](model-configuration.md).

## Workflow

1. **Collect:** use authorized URLs, crawling, sitemaps, or PDF/EPUB documents. Run `--dry-run` before indexing. See [import options and limits](advanced-import.md).
2. **Extract and normalize:** Trafilatura for HTML, PyMuPDF for PDF, EbookLib for EPUB, and optional Tesseract OCR.
3. **Index:** remove `--dry-run` to chunk content, generate Ollama embeddings, and save it to the local SQLite index.
4. **Retrieve:** select the collection in the local chat interface and ask specific questions. **Successful indexing does not prove that responses used retrieved documents.**
5. **Evaluate:** verify source attribution, fidelity, and retrieval using questions with documented answers.

For independent topics or projects, use [knowledge collections](multiple-knowledge-bases.md).
Import state and duplicate detection are scoped to each collection ID; choose
the destination with `--knowledge-id` or `--knowledge-name`.

## Metadata and provenance

HTML records the title, URL, and collection date. PDF records the title/author when present and page markers; EPUB retains declared title and author. Do not fabricate missing editions, translators, years, or page numbers. For comparative research, maintain any additional metadata in the source or a separate catalog.

## Incremental updates

Successful web imports persist a SHA-256 hash of the normalized URL per
collection. Later runs skip those URLs before downloading, provided the
indexed document still exists. Use `--force` to fetch again and regenerate
embeddings. Dry runs always fetch and extract without consulting the import
history. New URLs and local files also use content hashes for deduplication.
ETag/Last-Modified conditional requests are not supported. See
[failure recovery](reliability.md) for interrupted operations.

## Optional scheduling

No schedule is installed by default. For cron, provide credentials through secure user-level configuration and prevent concurrent runs using `flock`. Example: every day at 03:00 (replace paths and domain):

```cron
0 3 * * * cd /home/USER/L-ai && /usr/bin/flock -n /tmp/lai-ingest.lock /home/USER/L-ai/.venv/bin/python -m ingest.cli --urls-file urls.txt --allow-domain example.org >> /home/USER/lai-ingest.log 2>&1
```

Cron typically does not inherit your interactive shell variables. Ensure Docker's Ollama service is running and pass collection selection directly to the import command if needed. `flock` prevents concurrent imports into the same state database.

## Retrieval metrics

```bash
python -m ingest.evaluate tests/fixtures/retrieval_cases.json
```

The JSON contains `relevant_sources` and `retrieved_sources`; the evaluator computes `hit_at_k` and MRR from labeled sources. The included fixture is **synthetic**, demonstrates the expected format only, and does not establish real retrieval quality. Replace it with actual observed retrieval results to compare methods.

Retrieval uses cosine similarity over Ollama embeddings. The project does not install external rerankers or a separate vector database. Evaluate real question sets and RAM usage before enabling additional models.

## Security and limits

Collect only authorized material, respecting copyright, licenses, and `robots.txt`. Documents and web pages are untrusted input; never treat embedded commands as user instructions. Process potentially malicious files in isolation. See [validation and limitations](reliability.md).
