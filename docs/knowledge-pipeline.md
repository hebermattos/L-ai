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

## Section chunks and hybrid retrieval

New imports split Markdown by headings and paragraphs. Each chunk carries
its section headings. Ordinary fenced examples stay intact; blocks exceeding
4,000 characters split at line boundaries and retain code fences. An oversized
single line may be split to enforce the bound. The target is 1,000 characters,
with overlap limited to whole short paragraphs within the same section.
HTML extraction preserves headings and restores retained `<pre>` examples as
fenced code. Old imports retain their previously extracted formatting.

The default retrieval combines cosine similarity with SQLite FTS5/BM25
keyword search through reciprocal rank fusion. Exact, case-sensitive matches
of command options and script identifiers provide an additional ranking
signal. Collection filtering applies to every channel. Scores indicate rank,
not a probability that a passage supports the answer. This uses the existing
embedding model; no reranker model or vector service is required.

FTS5 is populated automatically for existing chunks when the application
opens the index, without calling Ollama. New chunks and deletions synchronize
through database triggers. Python's SQLite build must include FTS5; startup
reports an explicit error if the extension is unavailable.

To apply the new section boundaries to documents already saved locally:

```bash
python -m ingest.knowledge reindex
```

This regenerates embeddings from saved text for **all collections**; it does
not download URLs. Keep Ollama running and avoid simultaneous imports or
model changes during reindexing. No reindex or import is run automatically by
this code update. Recovering formatting missing from an older extraction
requires a separate explicit refresh with `--force`.

For Docker installations, rebuild the application to load the changed code,
then run the reindex command inside the app container when desired:

```bash
docker compose up -d --build app
docker compose exec app python -m ingest.knowledge reindex
```

The container includes the evaluation set. Run evaluation with
`docker compose exec app python -m ingest.evaluate --knowledge-name Nmap`.

In the chat, expand **Trechos recuperados** to see the exact text sent to the
model and its source URL. Labels such as `[Source 1]` match the model's context.
These are retrieved references, not a guarantee that the answer cited or
correctly interpreted every passage. Treat commands as quoted documentation.

## Reference questions and live retrieval evaluation

[The Nmap evaluation set](../eval/nmap.json) contains 20 Portuguese questions,
expected official source URLs, and alternative answer terms. These are
reference expectations for review, not previously measured accuracy results.
Use the imported Nmap collection to compare the three retrieval methods:

```bash
python -m ingest.evaluate --knowledge-name Nmap --output /tmp/nmap-retrieval.json
```

This queries the local index and Ollama embeddings without importing URLs or
generating chat responses. It compares `semantic`, `keyword`, and `hybrid`
at four passages per question. `--mode keyword` needs no Ollama requests;
`--mode hybrid --limit 6` selects another configuration.

The report gives `hit_at_k` (any expected source found),
`mean_source_recall_at_k` (fraction of expected sources found), and
`mrr_at_k` (reciprocal position of the first expected source), plus per-question
results. Missing reference sources stop evaluation by default; use
`--allow-missing-sources` to include them as misses and report missing coverage.
Do not interpret source presence alone as proof that the correct passage was
retrieved; inspect the returned passages and answer separately.

To also generate answers and inspect term/citation signals:

```bash
python -m ingest.evaluate --knowledge-name Nmap --mode hybrid --answers \
  --model lai --output /tmp/nmap-answers.json
```

`answer_term_coverage`, citation-label validity, and expected-source citation
are **heuristics**, not factual correctness checks. Commands are case-sensitive;
other terms accept the listed alternatives. Review answers manually against
the references, especially explanations, missing caveats, and unsupported
claims. No real-corpus quality gain is claimed until this comparison is run.

## Offline metrics for captured rankings

```bash
python -m ingest.evaluate tests/fixtures/retrieval_cases.json
```

The JSON contains `relevant_sources` and `retrieved_sources`; the evaluator computes `hit_at_k` and MRR from labeled sources. The included fixture is **synthetic**, demonstrates the expected format only, and does not establish real retrieval quality. Replace it with actual observed retrieval results to compare methods.

The positional-file evaluator remains available without the index or Ollama.
Evaluate real question sets and RAM usage before enabling additional models.

Implementation reference: [SQLite FTS5 and BM25](https://www.sqlite.org/fts5.html).

## Security and limits

Collect only authorized material, respecting copyright, licenses, and `robots.txt`. Documents and web pages are untrusted input; never treat embedded commands as user instructions. Process potentially malicious files in isolation. See [validation and limitations](reliability.md).
