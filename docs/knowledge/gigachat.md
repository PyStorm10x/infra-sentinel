# GigaChat API, сертификаты и локальные LLM

## GigaChat API

Облачная LLM Сбера. Используется в двух ролях:

- **генерация** — анализ инцидентов (`GigaChat-2`, строгий JSON) и ответы в
  RAG-чате (`max_tokens=400`);
- **эмбеддинги** — векторы для ChromaDB (размерность 1024).

### Переменные окружения

| Переменная | Назначение |
|---|---|
| `GIGACHAT_AUTH_KEY` | ключ авторизации (credentials из личного кабинета) |
| `GIGACHAT_SCOPE` | `GIGACHAT_API_PERS` / `GIGACHAT_API_B2B` / `GIGACHAT_API_CORP` |
| `GIGACHAT_BASE_URL` | `https://gigachat.devices.sberbank.ru/api/v1` |
| `GIGACHAT_VERIFY_SSL` | `true` (сертификаты Минцифры установлены) |

### Получение токена и вызов

```python
from gigachat import GigaChat

giga = GigaChat(
    credentials=settings.gigachat.auth_key,
    scope=settings.gigachat.scope,
    verify_ssl_certs=settings.gigachat.verify_ssl,
    model="GigaChat-2",
)
response = giga.chat({"messages": messages, "max_tokens": 400})
content = response.choices[0].message.content
```

Проверка доступности в Analyzer (`_check_gigachat_and_fallback`): POST на
`https://ngw.devices.sberbank.ru:9443/api/v2/oauth` с Basic-заголовком,
`RqUID` и `scope`. Ответы 402 (квота), 5xx, таймаут или сетевая ошибка →
`embedding_provider` переключается на `local`.

### Эмбеддинги

```python
giga.embeddings(texts=batch)   # батч до 32 текстов
```

Ответ разбирается `_parse_gigachat_embeddings` с упорядочиванием по `index`.
Пустой ключ → нулевые векторы (крайний случай; штатно работает
`FallbackEmbedder`).

## SSL-сертификаты Минцифры

Для GigaChat нужны сертификаты `russian_trusted_root_ca_pem.crt` и
`russian_trusted_sub_ca_pem.crt` (каталог `deploy/certs/`, монтируются в
`/certs`).

Проблема: если `SSL_CERT_FILE` указать только на сертификат Минцифры, Python
перестаёт доверять системным CA — падает загрузка моделей HuggingFace.
Решение ([ADR 020](../adr/020-ca-bundle-ssl.md)):

- `deploy/entrypoint-ca.sh` при старте собирает `/tmp/ca-bundle.crt`:
  системный `ca-certificates.crt` + все `/certs/*.crt`;
- `REQUESTS_CA_BUNDLE=/tmp/ca-bundle.crt`, `SSL_CERT_FILE=/tmp/ca-bundle.crt`,
  `SSL_CERT_DIR=/certs`;
- `ANONYMIZED_TELEMETRY=False` для ChromaDB.

## Локальные модели (CPU)

### Эмбеддинги

- `LOCAL_EMBEDDING_MODEL=intfloat/multilingual-e5-large` (1024 измерения).
- `sentence-transformers` + CPU-only `torch` (уже в образе).
- Ленивая загрузка, `normalize_embeddings=True`, кэш в volume `hf_cache`.

### Генерация для `/about`

- `LOCAL_LLM_MODEL=Qwen/Qwen2.5-0.5B-Instruct` по умолчанию.
- `infra_sentinel/api/local_llm.py`: `AutoTokenizer`, `AutoModelForCausalLM`,
  `model.eval()`, генерация под `threading.Lock` в `asyncio.to_thread`.
- Ограничения: вход 4096 токенов, `max_new_tokens=220`, `do_sample=False`,
  `repetition_penalty=1.1`, `no_repeat_ngram_size=3`.
- `apply_chat_template`, если у токенизатора есть шаблон; иначе fallback
  `role: content`.
- Можно поставить `Qwen/Qwen2.5-1.5B-Instruct`: качество выше, но больше RAM
  и время ответа.

## Graceful degradation

- Нет ключа / квота / сеть: инциденты создаются с `llm_fallback=true`
  (`unclassified`, `MEDIUM`, `unknown`), эмбеддинги — через локальный fallback.
- Известные типы событий вообще не требуют LLM — их разбирают правила
  `KNOWN_PATTERNS`.
- `/docs/ask` при недоступности модели возвращает `503`.
