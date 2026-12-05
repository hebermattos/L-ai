#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker not found. Install Docker Engine and Compose v2." >&2
  exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
  echo "Docker Compose v2 plugin not found." >&2
  exit 1
fi
if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Default settings copied to .env."
fi

# Read only the known configuration values; do not execute .env as shell code.
read_env_setting() {
  local key="$1"
  if [[ -f .env ]]; then
    sed -n "s/^${key}=//p" .env | tail -n 1 | tr -d '\r'
  fi
}

app_uid="${L_AI_UID:-$(read_env_setting L_AI_UID)}"
app_uid="${app_uid:-$(id -u)}"
app_gid="${L_AI_GID:-$(read_env_setting L_AI_GID)}"
app_gid="${app_gid:-$(id -g)}"
if [[ ! "$app_uid" =~ ^[0-9]+$ || ! "$app_gid" =~ ^[0-9]+$ ]]; then
  echo "L_AI_UID and L_AI_GID must be numeric user and group IDs." >&2
  exit 1
fi
for setting in "L_AI_UID=$app_uid" "L_AI_GID=$app_gid"; do
  if ! grep -q "^${setting%%=*}=" .env; then
    printf '%s\n' "$setting" >> .env
  fi
done
export L_AI_UID="$app_uid"
export L_AI_GID="$app_gid"

model="${L_AI_MODEL:-$(read_env_setting L_AI_MODEL)}"
model="${model:-qwen3:4b-instruct}"
context_length="${L_AI_CONTEXT_LENGTH:-$(read_env_setting L_AI_CONTEXT_LENGTH)}"
context_length="${context_length:-8192}"
num_parallel="${OLLAMA_NUM_PARALLEL:-$(read_env_setting OLLAMA_NUM_PARALLEL)}"
num_parallel="${num_parallel:-1}"
max_loaded_models="${OLLAMA_MAX_LOADED_MODELS:-$(read_env_setting OLLAMA_MAX_LOADED_MODELS)}"
max_loaded_models="${max_loaded_models:-1}"
embed_model="${L_AI_EMBED_MODEL:-$(read_env_setting L_AI_EMBED_MODEL)}"
embed_model="${embed_model:-nomic-embed-text}"
chat_model="${L_AI_CHAT_MODEL:-$(read_env_setting L_AI_CHAT_MODEL)}"
chat_model="${chat_model:-lai}"
gpu_backend="${L_AI_GPU:-$(read_env_setting L_AI_GPU)}"
gpu_backend="${gpu_backend:-none}"

# Select an optional GPU overlay while retaining the CPU-compatible default.
case "$gpu_backend" in
  none) ;;
  nvidia) export COMPOSE_FILE="compose.yaml:compose.gpu.nvidia.yaml" ;;
  amd) export COMPOSE_FILE="compose.yaml:compose.gpu.amd.yaml" ;;
  *)
    echo "L_AI_GPU must be one of: none, nvidia, amd." >&2
    exit 1
    ;;
esac

if [[ ! "$model" =~ ^[a-zA-Z0-9][a-zA-Z0-9._:/-]*$ ]]; then
  echo "L_AI_MODEL must be a valid Ollama model reference." >&2
  exit 1
fi
if [[ ! "$embed_model" =~ ^[a-zA-Z0-9][a-zA-Z0-9._:/-]*$ ]]; then
  echo "L_AI_EMBED_MODEL must be a valid Ollama model reference." >&2
  exit 1
fi
if [[ ! "$chat_model" =~ ^[a-zA-Z0-9][a-zA-Z0-9._:/-]*$ ]]; then
  echo "L_AI_CHAT_MODEL must be a valid Ollama model reference." >&2
  exit 1
fi
for value in "$context_length" "$num_parallel" "$max_loaded_models"; do
  if [[ ! "$value" =~ ^[1-9][0-9]*$ ]]; then
    echo "Context length and concurrency limits must be positive integers." >&2
    exit 1
  fi
done

# Explicit overrides are also forwarded to Compose, which otherwise reads .env.
export OLLAMA_NUM_PARALLEL="$num_parallel"
export OLLAMA_MAX_LOADED_MODELS="$max_loaded_models"

# Render a temporary model configuration, leaving the tracked template intact.
generated_modelfile="$(mktemp)"
trap 'rm -f "$generated_modelfile"' EXIT
sed -e "1s|^FROM .*|FROM ${model}|" \
    -e "s|^PARAMETER num_ctx .*|PARAMETER num_ctx ${context_length}|" \
    config/Modelfile > "$generated_modelfile"

docker compose up -d
docker compose exec -T ollama ollama pull "$model"
docker compose exec -T ollama ollama pull "$embed_model"
if [[ "$chat_model" != "lai" && "$chat_model" != "$model" ]]; then
  docker compose exec -T ollama ollama pull "$chat_model"
fi
docker compose exec -T ollama sh -c 'cat > /tmp/lai-Modelfile && ollama create lai -f /tmp/lai-Modelfile' < "$generated_modelfile"

echo
echo "Setup complete. Open http://localhost:3000 to chat with lai and manage documents."
