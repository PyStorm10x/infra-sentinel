# Документация интерфейсов и API Infra-Sentinel

## Базовая информация

- **Адрес сервера:** `http://localhost` через Nginx или `http://localhost:8000` при локальном запуске. Ниже указаны полные пути от корня сервера. [Как FastAPI обрабатывает запрос](../services/api.md).
- **Аутентификация:** Заголовок `X-API-Key` со значением из `.env` `ADMIN_API_KEY`
  - ТРЕБОВАЕТСЯ только для WRITE-эндпоинтов (POST/PUT) и подтверждения инцидентов
  - GET-эндпоинты являются публичными, доступны без ключа для дашбордов
- **Тип ответа:** JSON везде
- **Кодировка:** UTF-8

## Эндпоинты API

### GET /health

- **Описание:** Health check endpoint — доступен без ключа.
- **Ответ:** `{"status": "healthy", "version": "0.1.0", "environment": "development"}`
- **Код ответа:** 200
- **Аутентификация:** Не требуется

### GET /api/v1/metrics

- **Описание:** Получение списка метрик с optional фильтрацией. Доступно без ключа.
- **Параметры:**
  - `metric_name` (optional): Фильтр по имени метрики
  - `host` (optional): Фильтр по хосту
  - `limit` (default: 100): Максимум записей
- **Ответ:** `200`, список объектов MetricResponse или `[]`. Для Prometheus предназначен отдельный путь `/metrics`.
- **Аутентификация:** Не требуется

### GET /api/v1/metrics/latest/{metric_name}

- **Описание:** Получение последнего значения конкретной метрики. Доступно без ключа.
- **Параметры:**
  - `metric_name` (required): Название метрики
  - `host` (optional): Хост
- **Ответ:** `200`, объект MetricResponse или `null`, если значений нет.
- **Аутентификация:** Не требуется

### GET /api/v1/security/events

- **Описание:** Получение списка security событий с фильтрацией. Доступно без ключа.
- **Параметры:**
  - `event_type` (optional): Тип события
  - `source_ip` (optional): IP-адрес
  - `severity` (optional): Уровень серьезности
  - `limit` (default: 100): Максимум записей
  - `offset` (default: 0): Смещение
- **Ответ:** `200`, список SecurityEventResponse или `[]`, если нет совпадений.
- **Аутентификация:** Не требуется

### GET /api/v1/security/events/stats/summary

- **Описание:** Сводка по событиям безопасности в разрезе типа и уровня критичности.
  Единственный агрегатный запрос во всём API. Доступно без ключа.
- **Ответ:** Список объектов {event_type, severity, count}
- **Коды ошибок:**
  - Никаких 401 при чтении
- **Аутентификация:** Не требуется

### GET /api/v1/incidents

- **Описание:** Получение списка инцидентов с фильтрацией. Доступно без ключа.
- **Параметры:**
  - `severity` (optional): Фильтр по серьезности (LOW|MEDIUM|HIGH|CRITICAL)
  - `status` (optional): Фильтр по статусу (OPEN, ACKNOWLEDGED)
  - `limit` (default: 100): Максимум записей
  - `offset` (default: 0): Смещение
- **Ответ:** `200`, список IncidentResponse или `[]`, если нет совпадений.
- **Аутентификация:** Не требуется

### GET /api/v1/incidents/{incident_id}

- **Описание:** Получение конкретного инцидента по ID. Доступно без ключа.
- **Параметры:**
  - `incident_id` (required): ID инцидента
- **Ответ:** IncidentResponse или 404
- **Коды ошибок:**
  - 404: Инцидент не найден
- **Аутентификация:** Не требуется

### POST /api/v1/incidents/{incident_id}/acknowledge

- **Описание:** Подтверждение инцидента администратором. Требует административный ключ.
- **Параметры:**
  - Тело JSON обязательно. Поле `acknowledged_by` — подпись оператора, по умолчанию `"api"`. Пример: `{"acknowledged_by":"web-ui"}`.
- **Ответ:** Подтвержденный объект инцидента
- **Коды ошибок:**
  - 401: Неправильный или отсутствующий API ключ
  - 404: Инцидент не найден
- **Аутентификация:** ТРЕБУЕТСЯ заголовок `X-API-Key` со значением из `.env` `ADMIN_API_KEY`

### POST /api/v1/metrics

- **Описание:** Добавление записи метрики. Требует административный ключ.
  Позволяет вручную записать метрику (например, для тестирования или override).
- **Параметры:**
  - `metric_name` (required): Название метрики
  - `value` (required): Значение метрики
  - `host` (optional): Хост (по умолчанию: localhost)
  - `labels` (optional): Дополнительные метки
- **Ответ:** Объект MetricResponse, код 201 (Created)
- **Коды ошибок:**
  - 401: Неправильный или отсутствующий API ключ
- **Аутентификация:** ТРЕБУЕТСЯ заголовок `X-API-Key` со значением из `.env` `ADMIN_API_KEY`

## Форматы ответов

### IncidentResponse

```json
{
  "id": int,
  "timestamp": "2024-01-01T00:00:00Z",
  "title": "string",
  "description": "string",
  "incident_type": "string",
  "severity": "LOW|MEDIUM|HIGH|CRITICAL",
  "mitre_technique_id": "string",
  "recommended_action": "string",
  "explanation": "string",
  "status": "OPEN|ACKNOWLEDGED",
  "acknowledged_at": "datetime",
  "acknowledged_by": "string",
  "llm_fallback": bool,
  "created_at": "datetime"
}
```

### MetricResponse

```json
{
  "id": int,
  "timestamp": "2024-01-01T00:00:00Z",
  "metric_name": "string",
  "value": float,
  "host": "string",
  "labels": {}
}
```

### SecurityEventResponse

```json
{
  "id": int,
  "timestamp": "2024-01-01T00:00:00Z",
  "source_ip": "string",  // IPv4Address из asyncPG, Pydantic v2 сериализует в строку "203.0.113.42". None — для событий без IP.
  "event_type": "string",
  "user": "string",
  "raw_log": "string",
  "severity": "LOW|MEDIUM|HIGH|CRITICAL",
  "host": "string"
}
```

## Коды ошибок

- **401:** Unauthorized - отсутствует или неверный API ключ (только для WRITE-эндпоинтов)
- **404:** Not Found - запрашиваемый ресурс не найден
- **422:** Validation Error - неверные параметры запроса
