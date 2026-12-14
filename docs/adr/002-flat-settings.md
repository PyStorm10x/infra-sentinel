# ADR 002: Плоская структура настроек (Flat Settings)

## Статус: Accepted
## Дата: 2026-12-13
## Авторы: Infra-Sentinel Team

### Контекст

Настройки приложения (пароли базы данных, URL сервисов, ключи API) хранятся
в переменных окружения и в файле `.env`. Python-библиотека `pydantic-settings`
позволяет загружать их автоматически в Python-объект — достаточно описать
класс-модель с типами полей.

У `pydantic-settings` есть особенность: если описать вложенную модель
(`class Database(BaseModel): url: str`), библиотека **не будет** искать
переменные окружения формата `DATABASE_URL`. Вместо этого она ожидает одну
переменную с именем поля в формате JSON-строки, например `DATABASE={"url":
"postgres://..."}`. Это делает невозможным использование обычного `.env`-файла.

### Рассмотренные варианты

1. **Вложенные модели Pydantic**
   − Элегантно: `settings.database.url`.
   − Минус: переменные окружения в формате JSON, неудобный `.env`, сложность
     тестирования.

2. **Одна переменная `DATABASE_URL` + парсинг**
   − Просто: читаем одну строку, парсим вручную.
   − Минус: нет типизации, нужно писать парсер протокола `postgres://...`,
     теряется валидация Pydantic.

3. **Плоская структура с алиасами (выбрано)**
   − Каждая переменная окружения — отдельное поле класса.
   − Алиасы позволяют обращаться к полям как `settings.database.url` (через
     тонкие прокси-классы `View`), сохраняя удобный API.

### Принятое решение

Использовать **плоский** класс `Settings` с явными алиасами на переменные
окружения:

```python
# В .env:
DATABASE_URL=postgresql+asyncpg://user:pass@db:5432/sentinel

# В Python:
class Settings(BaseSettings):
    database_url: str = Field(default="postgres://...", alias="DATABASE_URL")
```

Для обратной совместимости и удобства добавлены тонкие прокси-классы
`_DatabaseView`, `_RedisView`, и т. д., которые позволяют писать
`settings.database.url`, `settings.chroma.host` — но внутри эти свойства
только читают плоские поля.

### Пример

```python
# Чтение из .env или переменных окружения:
from infra_sentinel.core.config import Settings
settings = Settings()

# Удобный доступ (через прокси):
settings.database.url      # "postgresql+asyncpg://..."
settings.database.host     # "db"
settings.chroma.host       # "chromadb"
settings.telegram.is_configured  # True/False

# Плоский доступ (для тестов и гибкости):
settings.database_url      # то же самое
settings.admin_api_key     # "мой-секретный-ключ"
```

### Последствия

**Плюсы:**
- Работает с обычным `.env` и переменными окружения docker-compose без JSON-обёрток.
- Типизация и валидация через Pydantic сохраняются.
- Тестируемо: тесты могут передать `Settings(DATABASE_URL="...")` напрямую.
- Прокси-классы (`settings.database.url`) дают читаемый API поверх плоских полей.

**Минусы:**
- Много boilerplate: каждое поле требует строковую переменную окружения + алиас.
- Прокси-классы — только для чтения, изменение `settings.database.url = ...`
  не сработает; нужно менять `settings.database_url`.
- Сложнее добавить новую «группу» настроек: нужно создавать новый `View`-класс.

### Связанные файлы

- `infra_sentinel/core/config.py` — реализация
- `docs/adr/002-flat-settings.md` — этот документ
