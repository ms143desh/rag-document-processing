#!/usr/bin/env bash
# Stop the RAG Document Processing API running in Docker.
#
# Usage: ./stop.sh [--purge] [--yes]
#   --purge  also delete the data volumes (uploaded files, Chroma/MongoDB vector data, registry)
#   --yes    do not ask for confirmation when purging
set -euo pipefail
cd "$(dirname "$0")"

PURGE=0 YES=0
for arg in "$@"; do
  case "$arg" in
    --purge) PURGE=1 ;;
    --yes|-y) YES=1 ;;
    -h|--help) sed -n '2,7p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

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

# include the optional "mongodb" profile so the bundled MongoDB container is stopped too
export COMPOSE_PROFILES=mongodb

command -v docker >/dev/null 2>&1 || { echo "Docker is not installed." >&2; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker daemon is not running; nothing to stop." >&2; exit 0; }

# Flush MongoDB to disk first: the bundled image does not always shut mongod down cleanly,
# and unflushed writes (recent chunks) could otherwise be lost.
if [[ "$(docker inspect -f '{{.State.Running}}' rag-document-processing-mongodb 2>/dev/null)" == "true" ]]; then
  docker compose exec -T mongodb mongosh --quiet --eval 'db.adminCommand({fsync: 1})' >/dev/null 2>&1 || true
fi

if [[ $PURGE -eq 1 ]]; then
  if [[ $YES -ne 1 ]]; then
    read -r -p "This permanently deletes all uploaded documents and vector data (Chroma and bundled MongoDB). Continue? [y/N] " answer
    [[ "$answer" =~ ^[Yy]$ ]] || { echo "Aborted."; exit 1; }
  fi
  echo "==> Stopping containers and removing the data volumes..."
  docker compose down --volumes --remove-orphans
else
  echo "==> Stopping containers (data volumes are kept)..."
  docker compose down --remove-orphans
fi
echo "==> Stopped."
