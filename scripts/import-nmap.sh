#!/usr/bin/env bash
# Scrape official HTML documentation into the local Nmap collection.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

dry_run=false
crawl=false
force=false
prefetch=2
while (( $# )); do
  option="$1"
  case "$option" in
    --dry-run) dry_run=true ;;
    --crawl) crawl=true ;;
    --force) force=true ;;
    --prefetch)
      if [[ $# -lt 2 || ! "$2" =~ ^[0-4]$ ]]; then
        echo "--prefetch requer um valor de 0 a 4." >&2
        exit 2
      fi
      prefetch="$2"
      shift ;;
    --help|-h)
      echo "Uso: bash scripts/import-nmap.sh [--dry-run] [--crawl] [--force] [--prefetch 0..4]"
      echo "--prefetch: antecipa downloads durante a indexação (padrão: 2; 0 desativa)."
      echo "--force: baixa novamente e regenera embeddings das URLs importadas."
      echo "Padrão: importa a lista oficial em lotes sequenciais de até 100 URLs."
      echo "--dry-run: extrai páginas sem criar coleção ou gerar embeddings."
      echo "--crawl: descobre até 40 páginas a partir do manual (profundidade 1)."
      exit 0 ;;
    *) echo "Opção desconhecida: $option" >&2; exit 2 ;;
  esac
  shift
done

python="${L_AI_PYTHON:-.venv/bin/python}"
if [[ ! -x "$python" ]]; then
  echo "Ambiente Python ausente. Execute primeiro: bash scripts/start-local.sh" >&2
  exit 1
fi

if [[ "$dry_run" != true ]]; then
  "$python" - <<'PY'
import os
from pathlib import Path
from ingest.rag import RagIndex

index = RagIndex(
    Path("knowledge/rag.sqlite3"),
    os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
    os.getenv("L_AI_EMBED_MODEL", "nomic-embed-text"),
)
try:
    if not any(item["name"] == "Nmap" for item in index.collections()):
        index.create_collection(
            "Nmap", "Documentação oficial de Nmap: comandos, NSE e serviços web; coleta por web scraping."
        )
finally:
    index.close()
PY
fi

args=(--allow-domain nmap.org --knowledge-name Nmap --prefetch "$prefetch")
if [[ "$crawl" == true ]]; then
  args+=(--url https://nmap.org/book/man.html --crawl --max-depth 1 --max-pages 40)
fi
if [[ "$dry_run" == true ]]; then
  args+=(--dry-run)
fi
if [[ "$force" == true ]]; then
  args+=(--force)
fi

export PYTHONUNBUFFERED=1
if [[ "$crawl" == true ]]; then
  exec "$python" -m ingest.cli "${args[@]}"
fi

# Keep the CLI's 100-URL limit; larger curated lists run in separate batches.
"$python" - "${args[@]}" <<'PY'
import subprocess
import sys
from pathlib import Path
from ingest.manifests import read_url_lines
from ingest.web import normalized_url

urls = list(dict.fromkeys(
    normalized_url(url, {"nmap.org"})
    for url in read_url_lines(Path("sources/nmap/official-urls.txt"))
))
if not urls:
    raise SystemExit("Lista de URLs vazia.")
failed = False
for offset in range(0, len(urls), 100):
    batch = urls[offset:offset + 100]
    print(f"Lote {offset // 100 + 1}/{(len(urls) + 99) // 100}: {len(batch)} URLs", flush=True)
    command = [sys.executable, "-m", "ingest.cli", *sys.argv[1:], "--max-urls", "100"]
    for url in batch:
        command.extend(["--url", url])
    result = subprocess.run(command, check=False)
    if result.returncode < 0 or result.returncode == 130:
        raise SystemExit(130)
    failed = failed or result.returncode != 0
raise SystemExit(1 if failed else 0)
PY
