# ADR 014: Абстракция провайдеров эмбеддингов и локальный fallback

## Статус: Accepted
## Дата: 2026-12-20
## Авторы: Infra-Sentinel Team

### Контекст

До появления абстракции эмбеддинги во всём коде считались только через GigaChat
(`_get_gigachat_embeddings` в `llm_agent.py`). Это создавало два риска:

1. **Зависимость от квоты и доступности GigaChat.** При исчерпании квоты (HTTP 402),
   недоступности API или пустом `GIGACHAT_AUTH_KEY` RAG-поиск и семантический поиск
   переставали работать. Старый fallback возвращал нулевые векторы — поиск по ним
   давал случайные результаты.
2. **Невозможность работать офлайн.** Демо-стенд без ключа GigaChat не мог
   наполнить ChromaDB осмысленными векторами.

При этом размерность векторов GigaChat (1024) совпадает с популярной локальной
моделью `intfloat/multilingual-e5-large` (1024), поэтому коллекции ChromaDB
технически совместимы.

### Рассмотренные варианты

1. **Оставить только GigaChat + нулевые векторы при сбое**
   − Минус: поиск деградирует до случайного, офлайн-режим невозможен.

2. **Жёстко перейти на локальную модель**
   − Плюс: работает без сети и квот.
   − Минус: качество эмбеддингов GigaChat для смешанных русско-английских текстов
     выше, а RAM контейнера растёт на ~1.5 ГБ.

3. **Абстракция `BaseEmbedder` с двумя реализациями и fallback-цепочкой (выбрано)**
   − Единый интерфейс `embed(texts) -> list[list[float]]`.
   − `GigaChatEmbedder` — облако, батчи по 32 текста.
   − `LocalEmbedder` — sentence-transformers, ленивая загрузка модели в потоке.
   − `FallbackEmbedder` — пробует primary, при ошибке переходит на fallback.

### Принятое решение

Введён модуль `infra_sentinel/analyzer/embedder.py`:

```text
BaseEmbedder (ABC)
├── GigaChatEmbedder   identity = "gigachat"
├── LocalEmbedder      identity = "local:<model_name>"
└── FallbackEmbedder   identity = "<primary>+<fallback>"
```

- **Фабрика `create_embedder(settings)`:**
  - `EMBEDDING_PROVIDER=local` → только `LocalEmbedder`;
  - `EMBEDDING_PROVIDER=gigachat` → `FallbackEmbedder(GigaChat, Local)`.
- **Ленивая загрузка.** `LocalEmbedder` создаёт `SentenceTransformer` только при
  первом `embed()` в `asyncio.to_thread`, чтобы не занимать RAM и не блокировать
  event loop при старте.
- **Нормализация.** `LocalEmbedder` вызывает `encode(..., normalize_embeddings=True)` —
  косинусное сходство в ChromaDB корректно только на нормализованных векторах.
- **Батчи GigaChat.** `GIGACHAT_EMBED_BATCH_SIZE = 32`: один HTTP-запрос на пачку
  вместо запроса на каждый текст.
- **Автопереключение в Analyzer.** При старте `analyzer/main.py` проверяет
  OAuth-эндпоинт GigaChat: 402/5xx/сетевая ошибка/пустой ключ → `embedding_provider=local`.
- **Общий кэш моделей.** В compose для `api` и `analyzer` смонтирован volume
  `hf_cache` (`/root/.cache/huggingface`), поэтому модель скачивается один раз.

### Последствия

**Плюсы:**
- RAG и семантический поиск работают при недоступности GigaChat.
- Офлайн-режим и демо без ключа GigaChat.
- Переключение провайдера в рантайме (`POST /api/v1/settings/embedding-provider`)
  без изменения кода-потребителя.
- Единая точка для тестов и моков (`embedder_identity`, `embedder_identities`).

**Минусы:**
- Локальная модель требует ~1.5 ГБ RAM и ~1 ГБ диска (кэш HuggingFace).
- Векторы GigaChat и локальной модели лежат в разных векторных пространствах,
  поэтому коллекции нельзя смешивать — это решено в [ADR 015](015-embedder-metadata-auto-reindex.md).
- Загрузка модели при первом запросе может занять десятки секунд.

### Связанные файлы

- `infra_sentinel/analyzer/embedder.py` — реализация абстракции
- `infra_sentinel/analyzer/main.py` — автопроверка GigaChat при старте
- `infra_sentinel/api/routers/settings.py` — переключение провайдера
- `deploy/docker-compose.yml` — volume `hf_cache`
- `docs/configuration.md` — `EMBEDDING_PROVIDER`, `LOCAL_EMBEDDING_MODEL`
