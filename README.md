# 🛡️ Infra-Sentinel

> Infrastructure monitoring and AI-powered security incident analysis, deployable behind Traefik.

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

**Live demo:** https://sentinel.\<domain\>

Infra-Sentinel collects host metrics and security events, detects anomalies with
Isolation Forest, analyzes incidents with GigaChat and MITRE ATT&CK context,
notifies on-call engineers via Telegram, and exposes a React SPA, Swagger UI,
Grafana, Prometheus and Loki behind a single Traefik entrypoint.

## Table of Contents

- [Screenshots](#screenshots)
- [What it does](#what-it-does)
- [Architecture](#architecture)
- [Tech stack](#tech-stack)
- [Services](#services)
- [Quick start](#quick-start)
- [Demo data](#demo-data)
- [Access model](#access-model)
- [Killer features](#killer-features)
- [Local development](#local-development)
- [Documentation](#documentation)
- [License](#license)

## Screenshots

![Dashboard](docs/screenshots/dashboard.png)

![Incidents](docs/screenshots/incidents.png)

![System Health](docs/screenshots/health.png)

> Placeholders are committed as empty files via `docs/screenshots/.gitkeep`.
> To capture real screenshots, open the deployed SPA at
> `https://sentinel.<domain>/dashboard`, `/incidents`, and `/health`, take
> full-page 1440×900 screenshots and save them with the same filenames.

## What it does

- **ML anomaly detection** — Isolation Forest flags CPU, memory, disk and
  network outliers and turns them into anomaly records.
- **LLM incident analysis** — GigaChat classifies events, explains the risk and
  recommends a response; graceful fallback keeps incidents flowing when the LLM
  is unavailable (`llm_fallback=true`).
- **MITRE ATT&CK mapping** — each incident is linked to an ATT&CK technique and
  the UI deep-links to `attack.mitre.org`.
- **Telegram alerting** — HIGH and CRITICAL incidents are pushed to a Telegram
  chat; delivery is skipped cleanly when the bot is not configured.
- **RAG search** — ChromaDB stores incident embeddings and MITRE context, powering
  semantic incident search with an optional GigaChat answer.
- **Live SSE feed** — new incidents are published through Redis Pub/Sub and
  streamed to the browser over Server-Sent Events without polling.

## Architecture

```mermaid
flowchart LR
    U[Browser] --> T[Traefik :80/:443]
    T -->|Host rule| FE[Frontend SPA :80]
    T -->|/api stripPrefix| API[FastAPI :8000]
    T -->|/docs /redoc /openapi.json /metrics /health| API
    T -->|/grafana| G[Grafana :3000]

    API --> DB[(PostgreSQL + TimescaleDB)]
    API --> R[(Redis)]
    API --> C[(ChromaDB)]
    API --> LLM[GigaChat API]

    COL[Collector] --> DB
    COL --> R
    AN[Analyzer] --> DB
    AN --> C
    AN --> LLM
    AN -->|sentinel.incidents.new| R
    AN --> TG[Telegram Bot API]

    DB --> API
    PR[Prometheus] --> COL
    PR --> NE[node-exporter]
    PR --> API
    LO[Loki] --> PT[Promtail]
    G --> PR
    G --> LO
```

All project services stay on the internal `sentinel-net`; only Traefik publishes
ports. Traefik strips `/api` before forwarding to FastAPI, and Grafana runs with
`GF_SERVER_SERVE_FROM_SUB_PATH=true` for `/grafana/`.

## Tech stack

| Layer | Technology | Purpose |
|---|---|---|
| Backend | FastAPI, SQLAlchemy 2 async, Pydantic v2 | REST API, SSE, validation |
| Database | PostgreSQL + TimescaleDB | Metrics, events, incidents |
| Cache / bus | Redis 7 | Pub/Sub for live incidents and events |
| AI | GigaChat API | Incident analysis and embeddings |
| ML | scikit-learn (Isolation Forest) | Anomaly detection |
| Vector store | ChromaDB | MITRE RAG and semantic search |
| Frontend | React 19, Vite, TypeScript, TanStack Query | SPA dashboard |
| Charts | Recharts | CPU/memory/severity/event charts |
| Observability | Prometheus, Loki, Promtail, Grafana | Metrics and logs |
| Edge | Traefik (external network) | TLS, routing, single entrypoint |
| Containers | Docker Compose | Local and server deployment |

## Services

| Service | Internal port | Exposure |
|---|---|---|
| frontend | 80 | via Traefik `/` |
| api | 8000 | via Traefik `/api`, `/docs`, `/health`, `/metrics` |
| grafana | 3000 | via Traefik `/grafana/` |
| collector | 9109 | internal Prometheus scrape |
| node-exporter | 9100 | internal Prometheus scrape |
| prometheus | 9090 | internal |
| loki | 3100 | internal |
| chromadb | 8000 | internal |
| postgres | 5432 | internal |
| redis | 6379 | internal |
| pgadmin | 80 | debug profile only (`--profile debug`) |

## Quick start

Prerequisites: Docker Engine with Compose v2, an existing Traefik instance on a
Docker network (default name `traefik`) and a DNS record pointing your domain to
the server.

```bash
git clone <repo-url>
cd infra-sentinel

# 1. Configure the deployment (secrets must be changed in production)
cp deploy/.env.example deploy/.env
$EDITOR deploy/.env

# 2. Deploy behind Traefik
chmod +x deploy/deploy.sh
./deploy/deploy.sh
```

`deploy/deploy.sh` validates `deploy/.env` and the Traefik network, starts the
stack with the Traefik override, waits for `https://$SENTINEL_DOMAIN/health`,
and prints the SPA, Swagger and Grafana URLs.

```text
https://sentinel.<domain>/          React SPA
https://sentinel.<domain>/docs      Swagger UI
https://sentinel.<domain>/grafana/  Grafana
```

## Demo data

Load 24 hours of synthetic metrics, security events, anomalies and incidents,
then index incidents in ChromaDB:

```bash
./deploy/deploy.sh --seed
# or, with the stack already running:
docker compose -f deploy/docker-compose.yml --profile demo exec api \
  python -m scripts.seed_demo
```

The seed is idempotent and uses the ORM only; the Chroma indexing script is
`scripts/index_incidents.py`.

## Access model

Public reads are open; mutations require `X-API-Key` (see
[ADR-012](docs/adr/012-access-model.md)).

| Method | Endpoints | API key |
|---|---|---|
| GET | `/health`, `/api/v1/status`, `/api/v1/metrics`, `/api/v1/anomalies`, `/api/v1/security/events`, `/api/v1/incidents`, `/api/v1/incidents/{id}`, `/api/v1/incidents/{id}/comments`, `/api/v1/incidents/export.csv`, `/api/v1/incidents/stream` | no |
| POST | `/api/v1/metrics`, `/api/v1/incidents/{id}/acknowledge`, `/api/v1/incidents/{id}/false-positive`, `/api/v1/incidents/bulk-acknowledge`, `/api/v1/incidents/{id}/comments`, `/api/v1/incidents/simulate`, `/api/v1/incidents/search` | `X-API-Key` |

```bash
curl -X POST \
  -H "X-API-Key: $ADMIN_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"acknowledged_by":"admin"}' \
  "https://sentinel.<domain>/api/v1/incidents/1/acknowledge"
```

## Killer features

1. `GET /api/v1/status` — health of DB, Redis, ChromaDB, LLM, Telegram and data
   freshness for the `/health` page.
2. `GET /api/v1/incidents/stream` — SSE stream backed by Redis Pub/Sub
   (`sentinel.incidents.new`).
3. `POST /api/v1/incidents/{id}/false-positive` — mark an incident as a false
   positive with acknowledgement metadata.
4. `POST /api/v1/incidents/bulk-acknowledge` — acknowledge selected incidents.
5. `POST/GET /api/v1/incidents/{id}/comments` — incident comment thread.
6. `POST /api/v1/incidents/simulate` — generate a synthetic event and CPU spike
   so the analyzer creates an incident within seconds.
7. `GET /api/v1/incidents/export.csv` — streaming CSV export with the same
   filters as the incidents list.
8. `POST /api/v1/incidents/search` — semantic search over incidents with
   ChromaDB and an optional GigaChat answer.

## Local development

```bash
pip install -e ".[dev]"
pytest
ruff check .
ruff format --check .
uvicorn infra_sentinel.api.main:app --reload --port 8000

cd frontend
npm install
npm run dev
```

See [frontend/README.md](frontend/README.md) for the SPA setup, theme tokens and
API-key gate details.

## Documentation

- [Getting started](docs/getting-started.md)
- [Architecture overview](docs/architecture/overview.md)
- [Data model](docs/data-model.md)
- [API reference](docs/api/api-reference.md)
- [Features](docs/features.md)
- [ADR index](docs/adr/README.md)
- [Developer docs index](docs/INDEX.md)

## License

[MIT](LICENSE)
