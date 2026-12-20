# ADR 018: Детерминированные правила вместо LLM для известных паттернов

## Статус: Accepted
## Дата: 2026-12-20
## Авторы: Infra-Sentinel Team

### Контекст

Каждое событие безопасности (`ssh_failed_login`, `sudo_command` и др.) и каждая
аномалия отправлялись в GigaChat. На типовых SSH-атаках это давало сотни
одинаковых запросов с предсказуемым ответом и быстро расходовало квоту.
При этом большинство событий относятся к нескольким известным типам, для
которых разбор полностью детерминирован.

### Рассмотренные варианты

1. **Всегда вызывать LLM**
   − Минус: дорого, медленно, зависит от квоты и доступности.

2. **Отключить LLM для всех событий**
   − Минус: теряется ценность AI-анализа для нестандартных событий.

3. **Гибрид: детерминированные правила для известных типов + LLM для остальных (выбрано)**
   − `KNOWN_PATTERNS` покрывает основные типы событий.
   − LLM вызывается только если паттерн не найден.

### Принятое решение

В `infra_sentinel/analyzer/llm_agent.py`:

- `KNOWN_PATTERNS` — словарь `event_type → {technique, severity, title,
  description, action, explanation}`. Подстановки `{count}` и `{ip}` в
  описании заполняются при создании инцидента.
- Покрытые типы: `ssh_failed_login` (T1110), `ssh_invalid_user` (T1110.001),
  `ssh_accepted_login` (T1078), `sudo_command` (T1548.003),
  `session_opened` (T1021.004).
- `_try_pattern_match` проверяет настройку `LLM_PATTERN_MATCHING_ENABLED`
  (по умолчанию `true`) и возвращает готовый разбор или `None`.
- Инцидент из паттерна создаётся с `llm_fallback=False` (это не fallback, а
  правило) и с массивом `raw_event_ids`.
- Для тривиальных INFO-событий (`TRIVIAL_EVENTS`: `session_opened`,
  `sudo_command`, `ssh_accepted_login`) LLM не вызывается даже без паттерна:
  создаётся информационный инцидент с `llm_fallback=True`.
- Метрики Prometheus:
  `incidents_pattern_matched_total{event_type}` и
  `incidents_llm_called_total{event_type}`.

### Последствия

**Плюсы:**
- Экономия ~70–80% токенов на типовых SSH-событиях.
- Детерминированность: одинаковые события дают одинаковый разбор.
- Работает без GigaChat для известных паттернов.
- Метрики позволяют видеть долю правил и долю вызовов LLM.

**Минусы:**
- Шаблонные описания менее гибкие, чем ответ модели.
- Список паттернов нужно поддерживать вручную; новые типы событий до
  добавления в `KNOWN_PATTERNS` идут через LLM.
- Отключение `LLM_PATTERN_MATCHING_ENABLED=false` возвращает старую схему
  (все события через LLM) — полезно для отладки.

### Связанные файлы

- `infra_sentinel/analyzer/llm_agent.py` — `KNOWN_PATTERNS`, `TRIVIAL_EVENTS`,
  `_try_pattern_match`, `_create_incident_from_pattern`
- `infra_sentinel/collector/metrics_export.py` — `INCIDENTS_PATTERN_MATCHED`,
  `INCIDENTS_LLM_CALLED`
- `.env.example` — `LLM_PATTERN_MATCHING_ENABLED`
