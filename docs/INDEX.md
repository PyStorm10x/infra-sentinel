# Индекс документации Infra-Sentinel

Центральный навигационный файл. Все ссылки ведут от корня репозитория.

---

## Навигация по разделам

### Начало работы

| Документ | Для кого | Что внутри |
|----------|----------|------------|
| [README.md](../README.md) | Все | Обзор проекта, стек, порты, быстрый старт |
| [docs/getting-started.md](getting-started.md) | **Новый разработчик** | Пошаговый старт с нуля, что нужно знать, термины |

### Архитектура

| Документ | Для кого | Что внутри |
|----------|----------|------------|
| [docs/architecture/overview.md](architecture/overview.md) | Все | Компоненты системы, потоки данных, диаграммы |
| [docs/data-model.md](data-model.md) | Разработчик | Модели БД, таблицы, связи, индексы |

### Сервисы

| Документ | Для кого | Что внутри |
|----------|----------|------------|
| [docs/services/api.md](services/api.md) | Разработчик | FastAPI, маршруты, аутентификация, lifespan |
| [docs/services/collector.md](services/collector.md) | Разработчик | Сбор метрик, парсинг логов, Prometheus export |
| [docs/services/analyzer.md](services/analyzer.md) | Разработчик | Isolation Forest, LLM-анализ, RAG, Telegram |

### API

| Документ | Для кого | Что внутри |
|----------|----------|------------|
| [docs/api/api-reference.md](api/api-reference.md) | Все | Полная спецификация эндпоинтов, схемы ответов |

### Инфраструктура

| Документ | Для кого | Что внутри |
|----------|----------|------------|
| [docs/infrastructure.md](infrastructure.md) | DevOps / Разработчик | Docker-Compose, базы данных, мониторинг, логирование |
| [docs/configuration.md](configuration.md) | Все | Все переменные окружения, .env, параметры |

### Разработка

| Документ | Для кого | Что внутри |
|----------|----------|------------|
| [docs/development.md](development.md) | Разработчик | Локальный запуск, тесты, CI/CD, код-стандарты |

### Архитектурные решения (ADR)

| Документ | Описание |
|----------|----------|
| [docs/adr/README.md](adr/README.md) | Индекс всех ADR |
| [docs/adr/001-architecture-decision-record.md](adr/001-architecture-decision-record.md) | Выбор стека технологий |
| [docs/adr/002-flat-settings.md](adr/002-flat-settings.md) | Плоская структура настроек |
| [docs/adr/003-timescaledb-hypertables-no-orm-fk.md](adr/003-timescaledb-hypertables-no-orm-fk.md) | TimescaleDB + отсутствие FK в ORM |
| [docs/adr/004-isolation-forest-anomaly-detection.md](adr/004-isolation-forest-anomaly-detection.md) | Isolation Forest для детекции аномалий |
| [docs/adr/005-rag-pipeline-chromadb-gigachat.md](adr/005-rag-pipeline-chromadb-gigachat.md) | RAG-пайплайн для анализа инцидентов |
| [docs/adr/006-resilient-background-services.md](adr/006-resilient-background-services.md) | Устойчивые фоновые сервисы |
| [docs/adr/007-timing-safe-api-key-comparison.md](adr/007-timing-safe-api-key-comparison.md) | Безопасное сравнение API-ключей |
| [docs/adr/008-graceful-degradation-llm-rag.md](adr/008-graceful-degradation-llm-rag.md) | Graceful Degradation при сбоях AI |
| [docs/adr/009-prometheus-metrics-export.md](adr/009-prometheus-metrics-export.md) | Prometheus Metrics Export |
| [docs/adr/010-sql-only-schema-no-migrations.md](adr/010-sql-only-schema-no-migrations.md) | SQL-only схема без миграций |

---

## Порядок чтения для нового разработчика

Если вы только присоединяетесь к проекту, читайте в этом порядке:

```
1. README.md          → Общий обзор
        ↓
2. getting-started.md → Что нужно знать, термины, пошаговый старт
        ↓
3. architecture/overview.md → Как устроена система
        ↓
4. data-model.md     → Как устроены данные
        ↓
5. services/api.md   → Как работает API
        ↓
6. services/collector.md → Как собираются данные
        ↓
7. services/analyzer.md → Как анализируются данные
        ↓
8. adr/README.md     → Почему принято именно так
```

---

## Структура папки docs

```
docs/
├── INDEX.md                          ← вы здесь
├── getting-started.md                ← пошаговый старт
├── data-model.md                     ← модели БД
├── infrastructure.md                 ← Docker, мониторинг
├── configuration.md                  ← переменные окружения
├── development.md                    ← разработка, тесты, CI/CD
├── architecture/
│   └── overview.md                   ← обзор архитектуры
├── api/
│   └── api-reference.md              ← спецификация API
├── services/
│   ├── api.md                        ← документация API-сервиса
│   ├── collector.md                  ← документация Collector
│   └── analyzer.md                   ← документация Analyzer
└── adr/
    ├── README.md                     ← индекс ADR
    ├── 001-architecture-decision-record.md
    ├── 002-flat-settings.md
    ├── 003-timescaledb-hypertables-no-orm-fk.md
    ├── 004-isolation-forest-anomaly-detection.md
    ├── 005-rag-pipeline-chromadb-gigachat.md
    ├── 006-resilient-background-services.md
    ├── 007-timing-safe-api-key-comparison.md
    ├── 008-graceful-degradation-llm-rag.md
    ├── 009-prometheus-metrics-export.md
    └── 010-sql-only-schema-no-migrations.md
```
