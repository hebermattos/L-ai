# Reliability, failure recovery, and testing

The local RAG index is stored in `knowledge/rag.sqlite3`; the import CLI keeps
resumable source state in `knowledge/.web-ingest.sqlite3`. Both paths are
ignored by Git. Back up `knowledge/` before making major changes.

## Operations and upgrades

Run manual Compose commands from the repository root. Select the same files
used by your deployment:

| Backend | Compose command prefix |
| --- | --- |
| Default (`none`) | `docker compose -f compose.yaml` |
| NVIDIA | `docker compose -f compose.yaml -f compose.gpu.nvidia.yaml` |
| AMD | `docker compose -f compose.yaml -f compose.gpu.amd.yaml` |

Append `ps`, `logs --tail=100`, `stop`, or `start` to that prefix. Setting
`L_AI_GPU` in `.env` does not make plain `docker compose` load an overlay;
setup selects it for its own subprocesses.

Back up first, then pull and recreate with the matching command pair:

```bash
# Default backend
docker compose -f compose.yaml pull
docker compose -f compose.yaml up -d

# NVIDIA backend
docker compose -f compose.yaml -f compose.gpu.nvidia.yaml pull
docker compose -f compose.yaml -f compose.gpu.nvidia.yaml up -d

# AMD backend
docker compose -f compose.yaml -f compose.gpu.amd.yaml pull
docker compose -f compose.yaml -f compose.gpu.amd.yaml up -d
```

Run only the pair matching your backend. Image tags are moving; pin tested
versions for repeatable upgrades. After an upgrade, check service logs and ask
a question whose answer is in an indexed document. Changing model or context
settings requires `bash scripts/setup.sh` to recreate `lai`.

## Backup and migration

The named `ollama_data` volume stores chat and embedding models. The local
`knowledge/` directory stores document text, embeddings, and import state.
Stop the stack and CLI imports before taking a consistent backup. Protect
`.env` and confirm backups can be restored. Avoid `docker compose down -v`;
it deletes the Ollama volume.

The previous Open WebUI stack used a separate Docker volume. This Compose file
does not mount or delete that volume. Existing documents are not automatically
migrated; export or re-import authorized source documents into the new index.

The default import state path is `knowledge/`. For previous installations using
`biblioteca/`, back up the local data and run `bash scripts/migrate-knowledge.sh`
before importing. The script renames the legacy directory only when
`knowledge/` does not exist; it refuses to merge directories or overwrite data.
When both directories exist, reconcile them manually; the ingestion CLI accepts
`--state` to select a database explicitly.

## Indexing and retrieval

The interface uploads and indexes documents synchronously. A failed embedding
request is reported and the previous indexed version is retained on updates.
The CLI stores ingestion progress and URL hashes per `(source, collection ID)`.
It skips completed web URLs before downloading; use `--force` to refresh them
and regenerate embeddings. Failed imports and missing documents are retried.
Local files retain content-based change detection. Run imports sequentially when
sharing a state database.

Successful indexing does not prove that the correct passage was retrieved.
Test with a question whose answer is unique to an imported document, check the
displayed sources, and verify that the answer is supported by those passages.
Retrieval combines keyword search with cosine similarity over Ollama embeddings and does not guarantee
an answer if relevant text was not extracted or ranked highly enough.

## Isolated tests

```bash
python -m unittest discover -s tests -v
```

CI checks Compose configuration, Bash scripts with syntax checks and
ShellCheck, and Python tests on Linux, Windows, and macOS. Tests mock Ollama
requests; they do not launch Docker or download models.

Install development dependencies in a virtual environment and run the same
Python checks as CI:

```bash
python -m pip install -r requirements-dev.txt
python -m ruff check ingest tests
python -m mypy
python -m unittest discover -s tests -v
python -m compileall -q ingest tests
# In a POSIX Bash environment:
for script in scripts/*.sh; do bash -n "$script"; done
shellcheck scripts/*.sh
```

The import CLI separates input preparation from source execution. Local and
remote PDFs share page-text extraction, while retaining their OCR policies,
metadata fallbacks, and error messages. Website imports are allowlisted,
bounded, and restricted to public HTTPS sources. See the [import guide](advanced-import.md).
