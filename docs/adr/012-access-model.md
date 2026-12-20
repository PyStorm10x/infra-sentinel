# ADR 012: Модель доступа «Публичное чтение + API-ключ на мутации»

## Статус: Accepted
## Дата: 2026-12-14
## Авторы: Infra-Sentinel Team

### Контекст

Необходимо было определить модель авторизации для API-сервиса Infra-Sentinel:
кто имеет доступ к чтению данных и кто имеет доступ к изменению (мутации).
В требованиях была публичность чтения (метрики для дашбордов, события для просмотра)
и защита запись/мутация административным ключом.

### Рассмотренные варианты

1. **Все эндпоинты требуют X-API-Key**
   − Преимущество: Простая модель, единая точка входа проверки
   − Минусы: Нельзя публиковать метрики в открытых Grafana дашбордах,
     нельзя делать GET /health для проверки работоспособности,
     нелогично требовать ключ для операций чтения, которые не имеют
    критической последствия.

2. **Подставление ключа на стороне nginx**
   − Предлагалось добавить X-API-Key в proxy_pass к бэкенду из конфига nginx.
   − Минусы: Ключ попал бы в конфигурацию контейнера, становился бы доступным
     любым, кто имеет доступ к nginx-логам или файлу конфига. Violation of
     the principle of least privilege — ключ должен быть known only to the client.
     Also, nginx cannot dynamically rotate keys. And the key would be sent over
     the network twice (nginx→backend and client→nginx), increasing attack surface.
   − Отклонено: ключ должен храниться у клиента, он подставляется при каждом
     запросе из localStorage интерцептором в `frontend/src/services/api.ts`.

3. **Полноценная аутентификация (сессии, JWT)**
   − Преимущество: Стандартный подход, возможность рола management.
   − Минусы: Избыточна для текущих потребностей, добавляет сложность,
     необходимость управления refresh токенами, вход в систему. Для внутреннего
     административского инструмента это избыточно на данном этапе.
   − План миграции на JWT планируется на будущее (см. ниже).

### Принятое решение

Раздельная модель доступа:
- **GET-эндпоинты** (/health, /metrics, /api/v1/security/events, /api/v1/incidents)
  — **публичные, без требования X-API-Key**. Чтение предназначено для
  дашбордов (Grafana, Prometheus), отладки и клиентских приложений.
- **POST/PUT/PATCH-эндпоинты** (/metrics, /api/v1/incidents/{id}/acknowledge)
  — **требуют X-API-Key** в заголовке. Зависимость verify_admin_key в FastAPI.

```python
# infra_sentinel/api/routers/metrics.py
# POST /metrics — защищен
dependencies = PROTECTED_WRITES  # [Depends(verify_admin_key)]

# infra_sentinel/api/routers/incidents.py
# POST /{id}/acknowledge — защищен
dependencies = [Depends(verify_admin_key)]
```

### Как клиентское приложение передает ключ

Frontend (React + Vite):
- Ключ вводится в форме ApiKeyGate
- Сохраняется в localStorage['admin_api_key']
- axios-интерцептор services/api.ts подставляет его в X-API-Key каждый запрос
- При 401 ключ удаляется из localStorage

```javascript
// frontend/src/services/api.ts
api.interceptors.request.use((config) => {
  const key = localStorage.getItem('admin_api_key');
  if (key) config.headers.set('X-API-Key', key);
  return config;
});
```

### Известные компромиссы

1. **Без полноценной аутентификации**: Нельзя отслеживать, кто именно
   совершил мутацию,除了用 admin_api_key. Планируется миграция на JWT
   в будущем для аудита per-user.

2. **LocalStorage уязвимости**: XSS-атака может прочитать ключ из localStorage.
   Мείррирование: ключ всё равно передается в каждом запросе, и защита
   timing-safe сравнение (secrets.compare_digest) минимизирует риск вывода ключа
   поtiming-анализу.

3. **Планируемая миграция на JWT**: В перспективе планируется замена
   статической переменной ADMIN_API_KEY на JWT-токены с ротацией и
   scopes. Это будет ADR в будущем.

### Связанные файлы

- `infra_sentinel/api/deps.py` — зависимость verify_admin_key
- `infra_sentinel/api/routers/metrics.py` — POST защищен, GET публичен
- `infra_sentinel/api/routers/incidents.py` — POST acknowledge защищен
- `infra_sentinel/api/routers/security.py` — GET события публичны
- `frontend/src/services/api.ts` — axios-клиент
- `frontend/src/components/ui/ApiKeyGate.tsx` — форма ввода ключа
- `docs/adr/007-timing-safe-api-key-comparison.md` — безопасное сравнение ключей

### Актуализация (2026-12-20)

Список защищённых (admin) эндпоинтов расширен:

| Эндпоинт | Метод | Ключ |
|---|---|---|
| `/api/v1/metrics` | POST | `X-API-Key` |
| `/api/v1/incidents/{id}/acknowledge` | POST | `X-API-Key` |
| `/api/v1/incidents/{id}/false-positive` | POST | `X-API-Key` |
| `/api/v1/incidents/bulk-acknowledge` | POST | `X-API-Key` |
| `/api/v1/incidents/{id}/comments` | POST | `X-API-Key` |
| `/api/v1/incidents/simulate` | POST | `X-API-Key` |
| `/api/v1/settings/embedding-provider` | POST | `X-API-Key` |

Публичными остаются все GET-эндпоинты, а также `POST /api/v1/incidents/search`
(семантический поиск) и `POST /api/v1/docs/ask` (RAG-чат по документации).
Ключ в `frontend/src/services/api.ts` подставляется интерцептором из
`localStorage['admin_api_key']`; в production ключ также может подставляться
на стороне nginx/Vite-прокси из переменной окружения, не попадая в бандл.