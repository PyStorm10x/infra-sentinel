# ADR 008: Graceful Degradation при сбоях LLM и RAG

## Статус: Accepted
## Дата: 2026-12-13
## Авторы: Infra-Sentinel Team

### Контекст

Агент анализа инцидентов (`LLMIncidentAgent`) зависит от трёх внешних систем:
1. **GigaChat** — LLM для анализа событий
2. **ChromaDB** — векторное хранилище для RAG-поиска
3. **Telegram Bot API** — отправка уведомлений

Все три сервиса могут быть недоступны: сеть, ключи, перезагрузка, перегрузка.
При этом система мониторинга должна продолжать работать — инциденты не должны
теряться из-за недоступности AI-сервисов.

### Рассмотренные варианты

1. **Прерывать обработку при любой ошибке**
   − Минус: если GigaChat недоступен, вся очередь инцидентов застаивается.

2. **Полное отключение AI-компонентов**
   − Минус: теряется вся ценность проекта — AI-анализ.

3. **Graceful Degradation с fallback (выбрано)**
   − Каждый компонент имеет запасное поведение.
   − Сбой одного не останавливает другие.
   − Инциденты создаются всегда, но с пометкой `llm_fallback=True`.

### Принятое решение

Каждый внешний вызов обернут в `try/except`, который возвращает запасное
поведение:

#### Fallback LLM-анализа

Когда GigaChat недоступен или вернул ответ, не проходящий валидацию схемы:

```python
# infra_sentinel/analyzer/llm_agent.py

FALLBACK_INCIDENT = {
    "incident_type": "unclassified",
    "severity": "MEDIUM",
    "mitre_technique_id": "unknown",
    "recommended_action": "Investigate the event manually.",
    "explanation": "LLM service unavailable. Event saved for manual review.",
}

async def _analyze_with_llm(self, event_text, mitre_context):
    try:
        # ... вызов GigaChat ...
    except Exception:
        logger.exception("LLM analysis failed, using fallback")
        return dict(FALLBACK_INCIDENT)  # ← запасной разбор
```

Признак fallback определяется по `incident_type == "unclassified"`:

```python
llm_fallback = analysis.get("incident_type") == "unclassified"
```

#### Fallback RAG

Когда ChromaDB или GigaChat embeddings недоступны:

```python
async def _search_mitre_rag(self, session, query_text, top_k=3):
    try:
        await self.initialize_rag()
        # ... поиск в ChromaDB ...
    except Exception:
        logger.exception("RAG search failed, using fallback")
        return []  # ← пустой контекст, модель разберёт без справочника
```

#### Fallback embeddings

Когда GigaChat embeddings API недоступен, используются нулевые векторы:

```python
except Exception:
    return [[0.0] * 1024 for _ in texts]  # ← нулевой вектор
```

Нулевой вектор в ChromaDB вернёт произвольные результаты — неидеально, но
не блокирует обработку.

#### Fallback Telegram

Когда Telegram не настроен или API недоступен:

```python
async def _send_telegram_alert(self, incident):
    if not self.settings.telegram.is_configured:
        return  # ← молча выходим, если не настроен
    try:
        # ... отправка ...
    except Exception:
        logger.exception("Failed to send Telegram alert")
        # ← инцидент создан, уведомление не отправлено, но обработка продолжается
```

### Последствия

**Плюсы:**
- Инциденты создаются всегда, независимо от состояния AI-сервисов.
- `llm_fallback=True` позволяет фильтровать инциденты: «разобранные ИИ» vs
  «требующие ручной проверки».
- Каждая зависимость падает независимо.

**Минусы:**
- Пользователь не видит разницы между «ИИ разобрал» и «ИИ недоступен» без
  проверки флага `llm_fallback`.
- Нулевые векторы ChromaDB дают случайные результаты — поиск техник может
  быть нерелевантным.
- Нет очереди повторных попыток: если GigaChat был недоступен 5 минут,
  инциденты за это время будут с `llm_fallback=True`.

### Связанные файлы

- `infra_sentinel/analyzer/llm_agent.py` — все fallback-механизмы
- `infra_sentinel/core/models.py` — поле `llm_fallback` в модели Incident

### Актуализация (2026-12-20)

- Fallback эмбеддингов изменён: вместо нулевых векторов при сбое GigaChat
  используется `FallbackEmbedder` с локальной моделью sentence-transformers
  ([ADR 014](014-embedder-abstraction-local-fallback.md)). Нулевые векторы
  остаются лишь крайним случаем, если упал и локальный провайдер.
- Для известных типов событий LLM намеренно не вызывается — срабатывают
  детерминированные правила, `llm_fallback=False`
  ([ADR 018](018-deterministic-pattern-matching.md)).
- Для тривиальных INFO-событий (`TRIVIAL_EVENTS`) создаётся информационный
  инцидент с `llm_fallback=True` без обращения к GigaChat.
