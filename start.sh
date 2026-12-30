#!/usr/bin/env bash
# Build and start the RAG Document Processing API in Docker.
#
# Usage: ./start.sh [--no-build] [--demo] [--logs]
#   --no-build  start without rebuilding the image
#   --demo      upload the sample documents in samples/ after startup
#   --logs      follow container logs after startup (Ctrl+C stops following, not the app)
set -euo pipefail
cd "$(dirname "$0")"

BUILD=1 DEMO=0 LOGS=0
for arg in "$@"; do
  case "$arg" in
    --no-build) BUILD=0 ;;
    --demo) DEMO=1 ;;
    --logs) LOGS=1 ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

info()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
fail()  { printf '\033[1;31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }

# Prevent concurrent start/stop runs (they would recreate/remove each other's containers)
LOCK_DIR="${TMPDIR:-/tmp}/rag-document-processing.lock"
if ! mkdir "$LOCK_DIR" 2>/dev/null; then
  if kill -0 "$(cat "$LOCK_DIR/pid" 2>/dev/null)" 2>/dev/null; then
    echo "ERROR: another start.sh/stop.sh is already running (pid $(cat "$LOCK_DIR/pid")). Wait for it to finish." >&2
    exit 1
  fi
  rm -rf "$LOCK_DIR" && mkdir "$LOCK_DIR"
fi
echo $$ > "$LOCK_DIR/pid"
trap 'rm -rf "$LOCK_DIR"' EXIT

command -v docker >/dev/null 2>&1 || fail "Docker is not installed. Install Docker Desktop: https://docs.docker.com/get-docker/"
docker info >/dev/null 2>&1 || fail "Docker daemon is not running. Start Docker Desktop and retry."
docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 is required ('docker compose')."

if [[ ! -f .env ]]; then
  cp .env.example .env
  fail "Created .env from .env.example. Add your OPENAI_API_KEY, ANTHROPIC_API_KEY or GOOGLE_API_KEY (free Gemini key) to .env, then re-run ./start.sh"
fi

env_value() { # last assignment wins; strips inline comments, quotes and whitespace
  local line
  line=$(grep -E "^[[:space:]]*$1=" .env | tail -n 1 || true)
  line=${line#*=}; line=${line%%#*}
  line=${line//\"/}; line=${line//\'/}
  line="${line#"${line%%[![:space:]]*}"}"; line="${line%"${line##*[![:space:]]}"}"
  echo "$line"
}

LLM_PROVIDER=$(env_value LLM_PROVIDER); LLM_PROVIDER=${LLM_PROVIDER:-openai}
EMBEDDING_PROVIDER=$(env_value EMBEDDING_PROVIDER); EMBEDDING_PROVIDER=${EMBEDDING_PROVIDER:-openai}
if [[ "$LLM_PROVIDER" == "openai" || "$EMBEDDING_PROVIDER" == "openai" ]] && [[ -z "$(env_value OPENAI_API_KEY)" ]]; then
  fail "OPENAI_API_KEY is empty in .env (required by LLM_PROVIDER=$LLM_PROVIDER / EMBEDDING_PROVIDER=$EMBEDDING_PROVIDER)"
fi
if [[ "$LLM_PROVIDER" == "anthropic" && -z "$(env_value ANTHROPIC_API_KEY)" ]]; then
  fail "ANTHROPIC_API_KEY is empty in .env (required by LLM_PROVIDER=anthropic)"
fi
if [[ "$LLM_PROVIDER" == "gemini" || "$EMBEDDING_PROVIDER" == "gemini" ]] && [[ -z "$(env_value GOOGLE_API_KEY)" ]]; then
  fail "GOOGLE_API_KEY is empty in .env (required by gemini). Get a free key at https://aistudio.google.com/apikey"
fi
if [[ "$EMBEDDING_PROVIDER" == "local" && "$(env_value INSTALL_LOCAL_EMBEDDINGS)" != "true" ]]; then
  fail "EMBEDDING_PROVIDER=local requires INSTALL_LOCAL_EMBEDDINGS=true in .env (image will include PyTorch)"
fi

VECTOR_STORE=$(env_value VECTOR_STORE); VECTOR_STORE=${VECTOR_STORE:-chroma}
MONGODB_URI_VALUE=$(env_value MONGODB_URI)
BUNDLED_MONGO=0
case "$VECTOR_STORE" in
  chroma) STORE_DESC="Chroma (embedded)" ;;
  mongodb)
    if [[ -z "$MONGODB_URI_VALUE" ]]; then
      BUNDLED_MONGO=1
      STORE_DESC="MongoDB (bundled mongodb-atlas-local container)"
    elif [[ "$MONGODB_URI_VALUE" =~ (localhost|127\.0\.0\.1) ]]; then
      fail "MONGODB_URI points to localhost, which is the API container itself inside Docker. Leave MONGODB_URI empty to use the bundled MongoDB, or use host.docker.internal for a MongoDB on your machine."
    else
      STORE_DESC="MongoDB (external, from MONGODB_URI)"
    fi ;;
  *) fail "VECTOR_STORE must be 'chroma' or 'mongodb' (got '$VECTOR_STORE')" ;;
esac
if [[ $BUNDLED_MONGO -eq 1 ]]; then
  export COMPOSE_PROFILES=mongodb
else
  # bundled MongoDB not needed for this configuration: stop it if it is still running (its data volume is kept)
  COMPOSE_PROFILES=mongodb docker compose rm --stop --force mongodb >/dev/null 2>&1 || true
fi

PORT=$(env_value APP_PORT); PORT=${PORT:-8000}
BASE_URL="http://localhost:${PORT}"
API_KEY_VALUE=$(env_value API_KEY)

if [[ $BUILD -eq 1 ]]; then
  info "Building image and starting (LLM=$LLM_PROVIDER, embeddings=$EMBEDDING_PROVIDER, vector store=$STORE_DESC)..."
  docker compose up -d --build
else
  info "Starting (vector store=$STORE_DESC)..."
  docker compose up -d
fi

info "Waiting for the API to become healthy at ${BASE_URL}/health ..."
for _ in $(seq 1 60); do
  if curl -fsS "${BASE_URL}/health" >/dev/null 2>&1; then
    HEALTHY=1; break
  fi
  if [[ "$(docker inspect -f '{{.State.Running}}' rag-document-processing-api 2>/dev/null)" != "true" ]]; then
    break
  fi
  sleep 2
done
if [[ "${HEALTHY:-0}" -ne 1 ]]; then
  MONGO_HEALTH=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{end}}' rag-document-processing-mongodb 2>/dev/null || true)
  if [[ $BUNDLED_MONGO -eq 1 && "$MONGO_HEALTH" != "healthy" ]]; then
    docker compose logs --tail 20 mongodb 2>/dev/null | cut -c1-300 || true
    fail "The bundled MongoDB container is not healthy (status: ${MONGO_HEALTH:-not running}), so the API cannot start. If its data came from an older version of this project, reset it with: ./stop.sh --purge"
  fi
  docker compose logs --tail 30 api || true
  fail "API did not become healthy. See the logs above (common causes: invalid API key, unreachable MONGODB_URI)."
fi

if [[ $DEMO -eq 1 ]]; then
  info "Uploading sample documents..."
  AUTH=()
  [[ -n "$API_KEY_VALUE" ]] && AUTH=(-H "X-API-Key: ${API_KEY_VALUE}")
  ARGS=()
  for f in samples/*.pdf samples/*.md samples/*.txt; do
    [[ -f "$f" && "$(basename "$f")" != "README.md" ]] && ARGS+=(-F "files=@${f}")
  done
  curl -fsS "${AUTH[@]+"${AUTH[@]}"}" "${ARGS[@]}" "${BASE_URL}/documents" \
    | python3 -c 'import json, sys
for d in json.load(sys.stdin): print("  ", d["document_id"], d["filename"], "pages=%s chunks=%s" % (d["pages"], d["chunks"]))' 2>/dev/null \
    || echo "   (upload failed - check ./start.sh --logs)"
fi

cat <<MSG

  RAG Document Processing is running
  ---------------------------------------
  Web app    : ${BASE_URL}/ui/
  Swagger UI : ${BASE_URL}/docs
  Health     : ${BASE_URL}/health
  Vector DB  : ${STORE_DESC}
  Logs       : docker compose logs -f api
  Stop       : ./stop.sh   (./stop.sh --purge also deletes stored documents/vectors)
MSG
if [[ $BUNDLED_MONGO -eq 1 ]]; then
  MPORT=$(env_value MONGODB_PORT)
  echo "  MongoDB    : mongodb://localhost:${MPORT:-27017}/?directConnection=true  (Compass/mongosh, local only)"
fi
echo

if [[ $LOGS -eq 1 ]]; then
  rm -rf "$LOCK_DIR"; trap - EXIT  # release the lock while following logs
  docker compose logs -f api
fi
