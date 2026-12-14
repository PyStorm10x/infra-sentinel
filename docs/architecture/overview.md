# Обзорная архитектура Infra-Sentinel

## Общая схема

Infra-Sentinel — это монорепозиторий на Python 3.11+ с архитектурой, разделенной на четыре основных компонента:

```
┌─────────────────────────────────────────────────────────────────┐
│                          INFRA-SENTINEL                         │
├─────────┬─────────────────────┬───────────────────────┬─────────┤
│  API    │   COLLECTOR       │     ANALYZER          │  DEVOPS │
│ (FastAPI│ (psutil + regex)   │ (ML + LLM)            │  (Docker)│
│ + Prom) │                   │                       │          │
├─────────┼─────────────────────┼───────────────────────┼─────────┤
│  ║       ║                   ║                     ║   ║     │
│  ║       ║                   ║                     ║   ║     │
│  ║   БД   ║                   ║                     ║   ║     │
│  ║ (PG+TS)║                   ║                     ║   ║     │
│  ║       ║                   ║                     ║   ║     │
│  ║       ║                   ║                     ║   ║     │
└─────────┴─────────────────────┴───────────────────────┴─────────┘
                                                     │
                                                    │
                                                    ▼
                                              ДОКУМЕНТАЦИЯ
                                                           │
                                              /docs
```

## Компоненты системы

### 1. API Сервис (FastAPI)
- **Роль:** Точка входа для всех взаимодействий с системой
- **Функционал:**
  - REST API endpoints для метрик, событий и инцидентов
  - Аутентификация через API ключ (X-API-Key header)
  - Health-check endpoints
  - Prometheus metrics endpoint (/metrics)
  - Telegram алерты при HIGH/CRITICAL инцидентах
- **Эндпоинты:**
  - `GET /api/v1/metrics` — чтение метрик
  - `GET /api/v1/security/events` — чтение событий безопасности
  - `GET /api/v1/incidents` — список инцидентов
  - `POST /api/v1/incidents/{id}/acknowledge` — подтверждение инцидента

### 2. Collector Service
- **Роль:** Сбор системных метрик и безопасных логов
- **Функционал:**
  - Сбор метрик psutil: CPU, RAM, диск, сеть, load average (интервал 10s)
  - Парсинг /var/log/auth.log: SSH-логин (успешный/неуспешный), sudo, invalid user, session events
  - Сохранение в PostgreSQL (таблицы metrics, security_events)
  - Зависимости: psutil, aiofiles

### 3. Analyzer Service
- **Роль:** ML-детекция аномалий и LLM-анализ инцидентов
- **Функционал:**
  - Isolation Forest (scikit-learn) для детекции аномалий в метриках
  - RAG-поиск в ChromaDB с техниками MITRE ATT&CK
  - GigaChat LLM для генерации анализа инцидентов
  - Fallback режим при недоступности LLM
  - Зависимости: scikit-learn, chromadb, gigachat

### 3. Инфраструктура
- **PostgreSQL + TimescaleDB:** Хранение метрик и событий (временные ряды)
- **Redis:** Кэширование и зависимость
- **ChromaDB:** Векторное хранилище для RAG (MITRE техники)
- **Prometheus + Grafana:** Мониторинг и визуализация метрик
- **Loki + Promtail:** Сбор и агрегация логов
- **Docker + docker-compose:** Оркестрация всех сервисов

## Взаимодействие потоков данных

1. **Сбор метрик:** Collector каждые 10s собирает метрики psutil → PostgreSQL
2. **Парсинг логов:** Collector парсит auth.log → PostgreSQL (security_events)
3. **ML-детекция:** Analyzer каждые 5min проверяет аномалии → incidents table
4. **LLM анализ:** При новом инциденте/аномалии → GigaChat + RAG → анализ + incident record
5. **Алертинг:** При severity HIGH/CRITICAL → Telegram бот
6. **Визуализация:** Grafana читает Prometheus + Loki → дашборды
