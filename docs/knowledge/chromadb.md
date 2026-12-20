# ChromaDB: векторное хранилище

## Что это

Векторная база данных: хранит документы, их эмбеддинги и метаданные, умеет
искать ближайшие по косинусному расстоянию. В проекте запускается как отдельный
сервис `chromadb/chroma:0.6.0` (клиент `chromadb>=0.6.0,<0.7`), данные — в томе
`chroma_data`.

## Подключение

```python
import chromadb

client = chromadb.HttpClient(host="chromadb", port=8000)
collection = client.get_or_create_collection(
    name="mitre_techniques",
    metadata={"hnsw:space": "cosine", "embedder": "local:intfloat/multilingual-e5-large"},
)
```

С хоста: `CHROMA_HOST=localhost`, `CHROMA_PORT=8001` (проброс порта).

## Коллекции проекта

| Коллекция | Что хранит | Кто наполняет |
|---|---|---|
| `mitre_techniques` | 10 техник MITRE ATT&CK (описания) | Analyzer при старте, `scripts/reindex_chroma.py` |
| `incidents` | инциденты (`title + description + explanation`) | `scripts/reindex_chroma.py` / `index_incidents.py` |
| `project_docs` | чанки markdown из `docs/` | `infra_sentinel/api/docs_index.py` |

## Основные операции

```python
collection.add(
    ids=["doc#0", "doc#1"],
    embeddings=[[...], [...]],
    documents=["текст 1", "текст 2"],
    metadatas=[{"source": "docs/a.md"}, {"source": "docs/b.md"}],
)

collection.query(query_embeddings=[query_vec], n_results=4)
# -> {"documents": [[...]], "metadatas": [[...]], "distances": [[...]], "ids": [[...]]}

collection.get(include=[])          # только id (быстро)
collection.peek(1)                  # первая запись — узнать размерность
collection.delete(ids=[...])
collection.count()
```

- `add` идемпотентен по `id`: повторная вставка того же id не создаёт дубль.
- `documents` — исходный текст; `embeddings` — векторы; `metadatas` — словарь
  скалярных значений (по ним можно фильтровать: `where={"source": ...}`).
- `include` ограничивает объём ответа (`include=[]` — только id).

## Метаданные и смена эмбеддера

`collection.metadata` хранит идентификатор фактического провайдера эмбеддингов
(`EMBEDDER_META_KEY = "embedder"`): `gigachat`, `local:<model>`,
`<primary>+<fallback>`. Разные модели дают разные векторные пространства даже
при одинаковой размерности 1024, поэтому при смене провайдера коллекцию нужно
пересоздать ([ADR 015](../adr/015-embedder-metadata-auto-reindex.md)).

```python
stored = collection.metadata.get("embedder")
if stored not in embedder_identities(embedder):
    client.delete_collection(name)
    collection = client.get_or_create_collection(name=name, metadata={...})
```

## Реиндексация

- `reindex_chroma(settings, embedder, force=False, recreate=False)` —
  техники и инциденты; инкрементально по id (`to_add` / `to_delete`),
  батчами по 100 инцидентов и 32 текста на запрос эмбеддингов.
- `DimensionMismatchError` — размерность векторов не совпала с коллекцией;
  лечится `recreate=True` (удаление и создание заново).
- `index_docs(embedder, host, port, force=False)` — документация: чанки по
  900 символов с перекрытием 100, границы по `## `.
- Автозапуск: фоновая задача в `lifespan` API; смена провайдера —
  `POST /api/v1/settings/embedding-provider`.

## Частые ошибки

- Смешивание векторов разных моделей — поиск возвращает мусор без ошибок.
- Забыть `normalize_embeddings=True` у sentence-transformers — косинусная
  метрика работает некорректно.
- Огромный `include` в `get()` — читается вся коллекция; для списка id
  используйте `include=[]`.
- Коллекция с другой размерностью после смены модели — `DimensionMismatchError`.
- Телеметрия ChromaDB шумит в логах — `ANONYMIZED_TELEMETRY=False` в Compose.
