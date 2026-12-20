# Pydantic v2 и pydantic-settings

## Назначение

Pydantic описывает структуру данных и проверяет её во время выполнения.
FastAPI использует модели Pydantic для валидации запросов и сериализации
ответов; `pydantic-settings` — для чтения настроек из переменных окружения.

## Модели API

```python
class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    engine: Literal["gigachat", "local"] = "gigachat"


class AskResponse(BaseModel):
    answer: str
    sources: list[str]
    engine: Literal["gigachat", "local"] = "gigachat"
```

- `Field(min_length=..., max_length=...)` — ограничения, дающие `422` при нарушении.
- `Literal[...]` — перечисление допустимых значений.
- Значение по умолчанию делает поле необязательным.
- Валидация происходит при создании модели (`AskRequest(**data)`); при ошибке
  выбрасывается `ValidationError`.

## Валидаторы

```python
@field_validator("severity")
@classmethod
def check_severity(cls, v: str) -> str:
    if v not in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}:
        raise ValueError("недопустимая критичность")
    return v
```

- `@field_validator` — проверка/преобразование одного поля.
- `@model_validator(mode="after")` — проверка нескольких полей.
- `model_config = ConfigDict(from_attributes=True)` — чтение из ORM-объектов
  (по атрибутам, а не по dict).

## Парсинг JSON от LLM

```python
result = LLMAnalysisResult.model_validate_json(content)
```

Строгий контракт: `severity` ограничен `LOW|MEDIUM|HIGH|CRITICAL`,
`recommended_action` и `explanation` — строки. Если GigaChat вернул невалидный
JSON, выбрасывается `ValidationError`, и агент переходит на `FALLBACK_INCIDENT`.

## Настройки (pydantic-settings)

В проекте используется **плоская** модель `Settings` с алиасами
([ADR 002](../adr/002-flat-settings.md)):

```python
class Settings(BaseSettings):
    environment: Literal["development", "staging", "production"] = Field(
        default="development", alias="ENVIRONMENT"
    )
    embedding_provider: Literal["gigachat", "local"] = Field(
        default="local", alias="EMBEDDING_PROVIDER"
    )
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)
```

- Алиас задаёт имя переменной окружения.
- `extra="ignore"` позволяет `.env` содержать лишние переменные.
- `populate_by_name=True` разрешает передавать и имя поля, и алиас (удобно в тестах).
- Вложенные группы доступны как property-обёртки: `settings.database.url`,
  `settings.chroma.url`, `settings.telegram.is_configured`.

### Валидатор production-секретов

```python
@model_validator(mode="after")
def _reject_placeholder_secrets(self):
    if self.environment == "production":
        if self.admin_api_key == "change-me-in-production":
            raise ValueError("ADMIN_API_KEY must be changed in production")
        ...
    return self
```

Приложение не стартует с дефолтными секретами в production.

## Практические советы

- Не мутируйте поля настроек без необходимости; для рантайм-переключений
  (провайдер эмбеддингов) меняйте `settings.embedding_provider` и пересоздавайте
  зависимый объект (`create_embedder`).
- Для сериализации дат в JSON используйте `datetime` — FastAPI/Pydantic
  выводят ISO-8601.
- Для deprecated-полей (`raw_event_id`) используйте `@computed_field` или
  синхронизацию в модели, чтобы не ломать клиентов.
- Не используйте `model_validate_json` для заведомо «грязного» текста LLM без
  очистки: снимите обёртки ```json```, вырежьте лишний текст до `{...}`.
