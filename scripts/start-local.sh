#!/usr/bin/env bash
# Run L-ai with native Ollama and Python, without Docker.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

model="${L_AI_MODEL:-qwen3:1.7b}"
export OLLAMA_BASE_URL="${OLLAMA_BASE_URL:-http://127.0.0.1:11434}"
export L_AI_CHAT_MODEL="${L_AI_CHAT_MODEL:-lai}"
export L_AI_EMBED_MODEL="${L_AI_EMBED_MODEL:-nomic-embed-text}"

for dependency in ollama curl python3; do
  if ! command -v "$dependency" >/dev/null 2>&1; then
    echo "Instale a dependência necessária: $dependency" >&2
    exit 1
  fi
done

if ! curl -fsS --max-time 2 "$OLLAMA_BASE_URL/api/tags" >/dev/null 2>&1; then
  case "$OLLAMA_BASE_URL" in
    http://127.0.0.1:11434|http://localhost:11434) ;;
    *) echo "Ollama indisponível em $OLLAMA_BASE_URL" >&2; exit 1 ;;
  esac
  echo "Iniciando Ollama..."
  log_dir="${XDG_STATE_HOME:-$HOME/.local/state}/lai"
  mkdir -p "$log_dir"
  nohup ollama serve > "$log_dir/ollama.log" 2>&1 &
  ready=false
  for ((attempt = 0; attempt < 30; attempt++)); do
    if curl -fsS --max-time 2 "$OLLAMA_BASE_URL/api/tags" >/dev/null 2>&1; then
      ready=true
      break
    fi
    sleep 1
  done
  if [[ "$ready" != true ]]; then
    echo "Ollama não iniciou. Consulte $log_dir/ollama.log" >&2
    exit 1
  fi
fi

# Use the same server for CLI commands and the application.
export OLLAMA_HOST="$OLLAMA_BASE_URL"
echo "Preparando os modelos $model e $L_AI_EMBED_MODEL..."
ollama pull "$model"
ollama pull "$L_AI_EMBED_MODEL"

# Render a temporary profile without changing the repository's Modelfile.
profile="$(mktemp)"
trap 'rm -f "$profile"' EXIT
printf 'FROM %s\n' "$model" > "$profile"
tail -n +2 config/Modelfile >> "$profile"
ollama create "$L_AI_CHAT_MODEL" -f "$profile"
rm -f "$profile"
trap - EXIT

echo "Preparando o ambiente Python..."
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-ingest.txt

echo "Abrindo L-ai em http://${L_AI_HOST:-127.0.0.1}:3000 — Ctrl+C para encerrar."
exec .venv/bin/python -m ingest.webapp
