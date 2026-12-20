# ADR (Architecture Decision Records) Index

Список всех архитектурных решений (Architecture Decision Records) проекта Infra-Sentinel.

| № | Название | Статус | Дата |
|---|----------|--------|------|
| [ADR 001](001-architecture-decision-record.md) | Выбор стека технологий | accepted | 2026-12-13 |
| [ADR 002](002-flat-settings.md) | Плоская структура настроек | accepted | 2026-12-13 |
| [ADR 003](003-timescaledb-hypertables-no-orm-fk.md) | TimescaleDB + отсутствие FK в ORM | accepted | 2026-12-13 |
| [ADR 004](004-isolation-forest-anomaly-detection.md) | Isolation Forest для детекции аномалий | accepted | 2026-12-13 |
| [ADR 005](005-rag-pipeline-chromadb-gigachat.md) | RAG-пайплайн для анализа инцидентов | accepted | 2026-12-13 |
| [ADR 006](006-resilient-background-services.md) | Устойчивые фоновые сервисы | accepted | 2026-12-13 |
| [ADR 007](007-timing-safe-api-key-comparison.md) | Безопасное сравнение API-ключей | accepted | 2026-12-13 |
| [ADR 008](008-graceful-degradation-llm-rag.md) | Graceful Degradation при сбоях AI | accepted | 2026-12-13 |
| [ADR 009](009-prometheus-metrics-export.md) | Prometheus Metrics Export | accepted | 2026-12-13 |
| [ADR 010](010-sql-only-schema-no-migrations.md) | SQL-only схема без миграций | accepted | 2026-12-13 |
| [ADR 011](011-frontend-spa.md) | Фронтенд как SPA (React + Vite + TanStack Query) | accepted | 2026-12-14 |
| [ADR 012](012-access-model.md) | Модель доступа «Публичное чтение + API-ключ на мутации» | accepted | 2026-12-14 |
| [ADR 013](013-nginx-grafana-subpath.md) | Единая точка входа nginx и Grafana за под-путем /grafana/ | accepted | 2026-12-14 |
| [ADR 014](014-embedder-abstraction-local-fallback.md) | Абстракция провайдеров эмбеддингов и локальный fallback | accepted | 2026-12-20 |
| [ADR 015](015-embedder-metadata-auto-reindex.md) | Метаданные эмбеддера в ChromaDB и авто-переиндексация | accepted | 2026-12-20 |
| [ADR 016](016-batched-incremental-reindex.md) | Батчевая и инкрементальная переиндексация ChromaDB | accepted | 2026-12-20 |
| [ADR 017](017-docs-rag-chat-local-llm.md) | RAG-чат по документации и локальная LLM | accepted | 2026-12-20 |
| [ADR 018](018-deterministic-pattern-matching.md) | Детерминированные правила вместо LLM для известных паттернов | accepted | 2026-12-20 |
| [ADR 019](019-adaptive-event-aggregation.md) | Адаптивная агрегация событий безопасности | accepted | 2026-12-20 |
| [ADR 020](020-ca-bundle-ssl.md) | Объединённый CA-бандл для GigaChat и HuggingFace | accepted | 2026-12-20 |
| [ADR 021](021-ci-cd-docker-hub-deploy.md) | CI/CD через GitHub Actions, Docker Hub и SSH-деплой | accepted | 2026-12-20 |
