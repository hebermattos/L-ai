# L-ai — Local AI with RAG

A small local chat interface for Ollama with retrieval-augmented generation
(RAG). Upload PDF, EPUB, TXT, or Markdown documents, then ask questions and
review the sources used in the answer. Documents and embeddings stay on this
machine; RAG does not train or change the model.

## Quick start

Install Git, Docker with Compose v2, and Bash. Memory and storage requirements
depend on the selected models and workload. See [platform and GPU setup](docs/platforms-and-gpu.md)
for Linux, Windows/WSL2, macOS, NVIDIA, and AMD notes.

```bash
git clone https://github.com/hebermattos/L-ai.git
cd L-ai
bash scripts/setup.sh
docker compose ps
```

Open **http://localhost:3000**. Setup starts Ollama and the interface, downloads
the default chat and embedding models, and creates the `lai` model profile.
Initial downloads require internet access. Do not run setup with `sudo`;
configure Docker access first.

For a machine with an Intel i7-7500U and approximately 20 GB RAM running on
CPU, start with `qwen3:1.7b`. Before running setup, copy `.env.example` to
`.env` and set `L_AI_MODEL=qwen3:1.7b`. See the
[recommended CPU configuration](docs/model-configuration.md#recommended-cpu-configuration).

## Run without Docker

With Ollama, Python 3.10+ (including venv), Bash, and curl installed, run:

```bash
bash scripts/start-local.sh
```

The script starts local Ollama if necessary, pulls `qwen3:1.7b` and
`nomic-embed-text`, creates the `lai` profile, installs Python dependencies
in `.venv`, and starts the app at **http://127.0.0.1:3000**. Press Ctrl+C to
stop the app; Ollama remains running. Override the model with
`L_AI_MODEL=another-model bash scripts/start-local.sh`. This script uses
exported environment variables and does not read `.env`.

Install [Ollama](https://ollama.com/download) natively for your operating
system, plus Python 3.10 or newer. Ollama may already run as a system service;
otherwise start `ollama serve` in its own terminal and leave it running. From
the repository root, set the first line of `config/Modelfile` to
`FROM qwen3:1.7b` for the recommended CPU configuration, then download the
models and create the chat profile:

```bash
c
```

In another terminal, create a Python environment, install the app dependencies,
and launch the interface:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-ingest.txt
export OLLAMA_BASE_URL=http://127.0.0.1:11434
export L_AI_CHAT_MODEL=lai
export L_AI_EMBED_MODEL=nomic-embed-text
python -m ingest.webapp
```

Open **http://127.0.0.1:3000**. The app binds only to localhost by default and
stores its index in `knowledge/rag.sqlite3`. On Windows, use an activated
virtual environment in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-ingest.txt
$env:OLLAMA_BASE_URL = "http://127.0.0.1:11434"
python -m ingest.webapp
```

Install Ollama separately using its Windows installer. Keep Ollama running
while using chat or indexing documents.

## Chat and documents

1. Select a knowledge collection in the left panel.
2. Upload a PDF, EPUB, TXT, or Markdown file. The interface extracts text,
   creates embeddings with Ollama, and saves the index in `knowledge/`.
3. Ask a question. Retrieved passages are included as context; sources appear
   below the answer.

Answers can be incorrect. Confirm important claims against the cited source.
Expand **Trechos recuperados** below an answer to inspect the exact passages
and source links supplied to the model. Retrieval combines keyword and semantic
search, including exact command options. New imports preserve document sections
and code examples. See [RAG evaluation](docs/knowledge-pipeline.md#reference-questions-and-live-retrieval-evaluation)
for the 20-question Nmap evaluation and existing-index upgrade instructions.
Scanned PDFs need selectable text in the web interface; the CLI optionally
supports local OCR with `--ocr`.

The chat model uses the `lai` profile. Setup defaults to `qwen3:4b-instruct`;
`qwen3:1.7b` is recommended for the CPU configuration above. Change model,
context length, or GPU backend in `.env`, then rerun setup. See
[model configuration](docs/model-configuration.md).

## Import from websites or the command line

For a ready-to-import Nmap collection with 150 official HTML sources and
optional crawling, see [Nmap knowledge base](sources/nmap/README.md).

The CLI can also import local PDF/EPUB files and authorized HTTPS pages,
crawls, sitemaps, and remote PDFs. Python dependencies are included in the
repository's runtime requirements:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-ingest.txt
python -m ingest.cli --url https://example.org/article \
  --allow-domain example.org --dry-run
```

Remove `--dry-run` to index the content. The Ollama API is bound to
`127.0.0.1:11434` for local CLI access only. Choose a collection with
`--knowledge-id` or `--knowledge-name`; the default collection is `Default`.
The CLI also supports `--crawl`, `--sitemap`, and optional local PDF `--ocr`.
See the [import guide](docs/advanced-import.md) for all formats, bounds, and
source safeguards. Never import content without authorization.

Create and list collections with `python -m ingest.knowledge`:

```bash
python -m ingest.knowledge create --name "Programming"
python -m ingest.knowledge list
```

## Operations and documentation

| Guide | Contents |
| --- | --- |
| [Import content](docs/advanced-import.md) | Folder manifests, web sources, PDF/EPUB, OCR, and limits |
| [Knowledge collections](docs/multiple-knowledge-bases.md) | Create, select, and use collections |
| [Model configuration](docs/model-configuration.md) | Variables, defaults, and resource planning |
| [Platform and GPU setup](docs/platforms-and-gpu.md) | Linux, Windows/WSL2, macOS, NVIDIA, and AMD |
| [Operations and reliability](docs/reliability.md) | Start/stop, upgrades, backup, migration, and tests |
| [Knowledge pipeline](docs/knowledge-pipeline.md) | Provenance, incremental updates, scheduling, and evaluation |

Ollama is exposed on loopback for local CLI use; the web interface is also
bound to loopback on port 3000. The Ollama model volume and local SQLite index
persist across restarts. Existing Open WebUI volumes are not mounted or
deleted by this stack; re-import documents into the new local index as needed.

## Repository layout

```text
.
├── compose.yaml
├── Dockerfile
├── config/Modelfile
├── knowledge/                 # Local index and import state, ignored by Git
├── ingest/                    # Chat UI, local RAG index, import CLI
├── requirements-ingest.txt
├── docs/
├── scripts/
└── tests/
```

## Language policy

Maintain code, identifiers, comments, CLI messages, model instructions, and
documentation in **English**. The assistant can answer in the user's requested
language, including Brazilian Portuguese.

References: [Ollama](https://ollama.com/library) and [Docker](https://docs.docker.com/).
