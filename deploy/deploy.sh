#!/usr/bin/env bash
# Deploy Infra-Sentinel behind an existing Traefik instance (ADR-013).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
ENV_FILE="$SCRIPT_DIR/.env"
SEED=false

for arg in "$@"; do
  case "$arg" in
    --seed)
      SEED=true
      ;;
    -h|--help)
      echo "Usage: $0 [--seed]"
      echo "  --seed  load demo data and index incidents in ChromaDB"
      exit 0
      ;;
    *)
      echo "Unknown argument: $arg" >&2
      exit 1
      ;;
  esac
done

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing $ENV_FILE. Copy deploy/.env.example to deploy/.env and fill secrets." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

if [[ -z "${SENTINEL_DOMAIN:-}" ]]; then
  echo "SENTINEL_DOMAIN is not set in deploy/.env" >&2
  exit 1
fi

TRAEFIK_NETWORK="${TRAEFIK_NETWORK:-traefik}"
if ! docker network inspect "$TRAEFIK_NETWORK" >/dev/null 2>&1; then
  echo "Traefik network '$TRAEFIK_NETWORK' not found. Set TRAEFIK_NETWORK in deploy/.env." >&2
  exit 1
fi

cd "$REPO_ROOT"

COMPOSE=(
  docker compose
  -f deploy/docker-compose.yml
  -f deploy/docker-compose.traefik.yml
  --env-file "$ENV_FILE"
)
if [[ "$SEED" == "true" ]]; then
  COMPOSE+=(--profile demo)
fi

echo "Starting Infra-Sentinel..."
"${COMPOSE[@]}" up -d --build

HEALTH_URL="https://${SENTINEL_DOMAIN}/health"
echo "Waiting for $HEALTH_URL ..."
HEALTHY=false
for _ in $(seq 1 90); do
  if curl -fsS --max-time 5 "$HEALTH_URL" >/dev/null 2>&1; then
    HEALTHY=true
    break
  fi
  sleep 1
done

if [[ "$HEALTHY" != "true" ]]; then
  echo "Health check failed after 90s. Current containers:" >&2
  "${COMPOSE[@]}" ps >&2
  exit 1
fi

if [[ "$SEED" == "true" ]]; then
  echo "Seeding demo data..."
  "${COMPOSE[@]}" exec -T api python -m scripts.seed_demo
  echo "Indexing incidents in ChromaDB..."
  "${COMPOSE[@]}" exec -T api python -m scripts.index_incidents
fi

echo "Infra-Sentinel is up:"
echo "  SPA:     https://${SENTINEL_DOMAIN}/"
echo "  Docs:    https://${SENTINEL_DOMAIN}/docs"
echo "  Grafana: https://${SENTINEL_DOMAIN}/grafana/"
