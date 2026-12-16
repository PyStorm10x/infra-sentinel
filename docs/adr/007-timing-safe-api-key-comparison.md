# ADR 007: Безопасное сравнение API-ключей

## Статус: Accepted
## Дата: 2026-12-13
## Авторы: Infra-Sentinel Team

### Контекст

Административный API-ключ (`ADMIN_API_KEY`) защищает запись метрик, чтение
событий безопасности и управление инцидентами. Ключ передаётся в заголовке
`X-API-Key` каждого запроса.

При сравнении ключа от клиента с эталонным ключом из настроек важно
использовать безопасную операцию сравнения.

### Рассмотренные варианты

1. **Обычное сравнение `==`**
   ```python
   if request_key == expected_key:
       # OK
   ```
   − Минус: оператор `==` в Python возвращает `False` при первом несовпавшем
     символе. Время ответа зависит от количества совпавших префиксов.

2. **`secrets.compare_digest()` (выбрано)**
   ```python
   if secrets.compare_digest(request_key, expected_key):
       # OK
   ```
   − Всегда выполняется за одно и то же время, независимо от совпадений.

### Принятое решение

Использовать `secrets.compare_digest()` в зависимости `verify_admin_key`:

```python
# infra_sentinel/api/deps.py


async def verify_admin_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    settings: Settings = request.app.state.settings
    expected = settings.admin_api_key

    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(
            status_code=401, detail="Недействительный или отсутствующий административный API-ключ"
        )
```

### Что такое timing attack

Если сравнение завершается на первом несовпавшем символе, атакующий может
измерить время ответа сервера и определить, сколько первых символов ключа
угаданы верно:

```
Ключ: abcdef123456

Тест "abc..." → 10ms (3 символа совпали)
Тест "abd..." → 8ms (2 символа совпали)
Вывод: первый символ 'a' верный, второй 'b' верный, третий не 'd'
```

Повторяя это посимвольно, можно восстановить ключ за 16 запросов (для 16-символьного ключа).

`secrets.compare_digest()` сравнивает посимвольно, но **всегда проходит все
символы**, поэтому время ответа не зависит от совпадений.

### Последствия

**Плюсы:**
- Защита от timing-атак на сравнение ключей.
- Стандартная функция Python, не требует сторонних библиотек.

**Минусы:**
- Не защищает от других векторов атак: brute-force, перехват ключа в сети
  без TLS, утечку через логи.
- В текущей реализации ключ всё равно сравнивается для каждого запроса —
  нет кэширования сессии. Для production рекомендуется добавить rate limiting.

### Связанные файлы

- `infra_sentinel/api/deps.py` — реализация зависимости
- `infra_sentinel/api/routers/metrics.py` — использование `verify_admin_key`
- `infra_sentinel/api/routers/security.py` — использование `verify_admin_key`
- `infra_sentinel/api/routers/incidents.py` — использование `verify_admin_key`
