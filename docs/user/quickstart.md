# Быстрый старт Infra-Sentinel

## Развертывание системы

```bash
# 1. Клонирование репозитория
git clone https://github.com/your-org/infra-sentinel.git
cd infra-sentinel

# 2. Настройка окружения
cp .env.example .env
# Внести изменения в .env файл (обязательные переменные: ADMIN_API_KEY, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID)

# 3. Запуск через Docker Compose
docker compose -f deploy/docker-compose.yml up -d

# 4. Проверка работы
curl http://localhost:8000/health
# Должен вернуться: {"status": "healthy", "version": "0.1.0"}
```

### Доступ к интерфейсам

| Сервис | Адрес | Описание |
|--------|-------|----------|
| **API** | `http://localhost/api/v1` (через nginx) или `http://localhost:8000` (при прямом запуске) | REST API — часть публичных GET-эндпоинтов доступны без ключа, WRITE-эндпоинты защищены X-API-Key |
| **Grafana** | `http://localhost/grafana/` | Дашборды (логин: admin/admin) |
| **Loki** | `http://localhost:3100` | Поиск и анализ логов (через nginx или напрямую) |
| **Prometheus** | `http://localhost:9090` | Сбор метрик и временные ряды (для scrape) |
| **ChromaDB** | `http://localhost:8001` | Vector store для RAG поиска (внутренний интерфейс) |
| **pgAdmin** | `http://localhost:5050` | Управление PostgreSQL (опционально, только dev) |

### Публичные эндпоинты (без X-API-Key)
Следующие эндпоинты доступны для чтения без административного ключа — их используют дашборды и Prometheus:

- `GET /health` — health check
- `GET /api/v1/metrics` — чтение метрик для дашбордов (Prometheus scrape)
- `GET /api/v1/security/events` — чтение событий безопасности
- `GET /api/v1/incidents` — список инцидентов

### Эндпоинты, требующие X-API-Key
Ключ X-API-Key из `.env` `ADMIN_API_KEY` нужен только для WRITE-операций:

- `POST /api/v1/metrics` — добавление метрики вручную
- `POST /api/v1/incidents/{id}/acknowledge` — подтверждение инцидента

Примеры:

```bash
# Health check (без ключа)
curl http://localhost/health
# → {"status": "healthy", "version": "0.1.0", "environment": "development"}

# Метрики (без ключа)
curl http://localhost/api/v1/metrics

# События (без ключа)
curl http://localhost/api/v1/security/events

# Подтверждение инцидента (С КЛЮЧЕМ)
curl -X POST \
     -H "X-API-Key: $ADMIN_API_KEY" \
     -H "Content-Type: application/json" \
     -d '{"acknowledged_by":"admin"}' \
     http://localhost/api/v1/incidents/1/acknowledge
# ↓ $ADMIN_API_KEY берется из .env (экспорт: `export ADMIN_API_KEY=...` или ручная подстановка)
```

### Настройка алертов в Telegram

1. Получите токен бота через @BotFather в Telegram
2. Получите ваш Chat ID (через @userinfobot или similar)
3. Внесите значения в .env:
   - `TELEGRAM_BOT_TOKEN=your_bot_token`
   - `TELEGRAM_CHAT_ID=your_chat_id`
4. При создании инцидента severity **HIGH** или **CRITICAL** будет автоматически отправлено сообщение в Telegram.

### Настройка MITRE RAG анализа

Система автоматически ищет релевантные техники MITRE ATT&CK при создании инцидента:
- Анализируется тип события и описание
- Поиск происходит в ChromaDB через GigaChat embeddings
- Возвращаются топ-3 релевантные техники с ID (например, T1110 для Brute Force)
- Результат включается в анализ инцидента в поле `mitre_technique_id`
