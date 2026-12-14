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

### Новые ADR (последние)

Следующие ADR добавляются в рамках ревизии документации:

- [ADR <номер>: Фронтенд как SPA (React + Vite + TanStack Query)](#adr-фронтенд-как-spa-react--vite--tanstack-query)
- [ADR <номер>: Модель доступа «публичное чтение + API-ключ на мутации»](#adr-модель-доступа-публичное-чтение--api-ключ-на-мутации)
- [ADR <номер>: Единая точка входа nginx и Grafana за под-путем /grafana/](#adr-единая-точка-входа-nginx и-grafana-за-под-путем-grafana)

*Последнее обновление: 2026-12-14 — ревизия документации.
Новые ADR будут нумероватьсяcontinuing от 011.*