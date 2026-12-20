# ADR 019: Адаптивная агрегация событий безопасности

## Статус: Accepted
## Дата: 2026-12-20
## Авторы: Infra-Sentinel Team

### Контекст

При SSH brute-force за минуту может появиться десятки и сотни событий
`ssh_failed_login`. Создавать по инциденту на каждое событие (и тем более
вызывать LLM на каждое) нецелесообразно: аналитику нужен один инцидент на
серию однотипных событий, а системе — один разбор.

При этом фиксированное окно агрегации плохо подходит: при тихой работе оно
слишком короткое, при активной атаке — слишком длинное.

### Рассмотренные варианты

1. **Один инцидент на событие**
   − Минус: лавина инцидентов, расход токенов.

2. **Фиксированное окно агрегации**
   − Минус: не адаптируется к интенсивности событий.

3. **Адаптивное окно по частоте + группировка по `event_type` (выбрано)**
   − Окно зависит от числа необработанных WARNING-событий за 10 минут.
   − Группа по `event_type` хранит массив id событий и массив IP.

### Принятое решение

В `LLMIncidentAgent`:

- `_compute_adaptive_window`:

  | Необработанных WARNING за 10 мин | Окно агрегации |
  |---|---|
  | ≥ 20 | 5 минут |
  | ≥ 5 | 15 минут |
  | ≥ 2 | 30 минут |
  | иначе | 60 минут |

- `_get_aggregated_events` — SQL с `GROUP BY event_type`:
  - `ARRAY_AGG(DISTINCT source_ip)` — все IP группы;
  - `ARRAY_AGG(id ORDER BY id)` — все id событий;
  - `COUNT(*)`, `MIN(timestamp)`;
  - `HAVING COUNT(*) >= AGGREGATION_MIN_COUNT` (по умолчанию 2);
  - `LIMIT AGGREGATION_MAX_GROUP_SIZE` (по умолчанию 100);
  - исключаются события, уже упомянутые в `incidents.raw_event_ids` или
    `incidents.raw_event_id`.
- `process_aggregated_event`:
  - пробует `_try_pattern_match(event_type, count, ip_label)`;
  - при совпадении создаёт один инцидент с `raw_event_ids` и `llm_fallback=False`;
  - иначе вызывает LLM один раз на всю группу и создаёт инцидент с массивом
    `raw_event_ids`.
- В модели `Incident` появилось поле `raw_event_ids` (`INTEGER[]`, GIN-индекс);
  `raw_event_id` оставлен как deprecated-алиас первого элемента для обратной
  совместимости API.
- Миграция существующих данных — `scripts/migrate_incident_events.py`.
- Метрики: `incidents_aggregated_events_total{window,min_count}`,
  `incidents_aggregated_groups_total`.

### Последствия

**Плюсы:**
- Один инцидент на серию однотипных событий.
- Число запросов к LLM не растёт линейно с числом событий.
- Аналитик видит все IP и все id событий инцидента.
- Гибкость: окно и пороги настраиваются через `AGGREGATION_*`.

**Минусы:**
- Группировка по `event_type` без разделения по хосту/IP: разные источники
  одного типа попадают в одну группу.
- При задержке обработки события старше окна не догоняются.
- Дубликат-защита в LLM-ветке основана на `ILIKE` по описанию за последний
  час — эвристика, не уникальный индекс.

### Связанные файлы

- `infra_sentinel/analyzer/llm_agent.py` — агрегация и разбор групп
- `infra_sentinel/core/models.py` — `Incident.raw_event_ids`
- `deploy/init-db.sql` — колонка `raw_event_ids` и GIN-индекс
- `scripts/migrate_incident_events.py` — миграция данных
- `infra_sentinel/collector/metrics_export.py` — метрики агрегации
