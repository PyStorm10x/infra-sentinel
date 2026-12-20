"""Конфигурация приложения на базе pydantic-settings.

Настройки объявлены ПЛОСКИМ списком полей с явными алиасами на переменные
окружения. Вложенные модели pydantic намеренно не используются: pydantic-settings
не прокидывает обычные переменные окружения (``DATABASE_URL``, ``CHROMA_HOST``,
...) во вложенные ``BaseModel`` — для вложенного поля он ожидает одну переменную
в формате JSON. Плоские поля позволяют работать с обычным ``.env`` и переменными
из docker-compose.

Подробности и обоснование решения — в ADR-0001 (docs/adr/0001-flat-settings.md).
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

# Значения-заглушки, которые не должны попасть в работающее развёртывание.
_INSECURE_DEFAULTS = frozenset({"change-me-in-production", "change-me-in-production-too", ""})


class Settings(BaseSettings):
    """Корневые настройки приложения (плоская структура, управляется из окружения)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        populate_by_name=True,
    )

    # ─── API ───
    api_host: str = Field(default="0.0.0.0", alias="API_HOST")
    api_port: int = Field(default=8000, alias="API_PORT")

    # ─── База данных (PostgreSQL + TimescaleDB) ───
    database_url: str = Field(
        default="postgresql+asyncpg://sentinel:sentinel_pass@localhost:5432/sentinel",
        alias="DATABASE_URL",
    )
    database_host: str = Field(default="localhost", alias="DATABASE_HOST")
    database_port: int = Field(default=5432, alias="DATABASE_PORT")
    database_user: str = Field(default="sentinel", alias="DATABASE_USER")
    database_password: str = Field(default="sentinel_pass", alias="DATABASE_PASSWORD")
    database_name: str = Field(default="sentinel", alias="DATABASE_NAME")

    # ─── Redis ───
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    redis_host: str = Field(default="localhost", alias="REDIS_HOST")
    redis_port: int = Field(default=6379, alias="REDIS_PORT")
    redis_db: int = Field(default=0, alias="REDIS_DB")

    # ─── ChromaDB (векторное хранилище) ───
    chroma_host: str = Field(default="localhost", alias="CHROMA_HOST")
    chroma_port: int = Field(default=8001, alias="CHROMA_PORT")

    # ─── GigaChat ───
    gigachat_base_url: str = Field(
        default="https://gigachat.devices.sberbank.ru/api/v1",
        alias="GIGACHAT_BASE_URL",
    )
    gigachat_auth_key: str = Field(default="", alias="GIGACHAT_AUTH_KEY")
    gigachat_scope: str = Field(default="GIGACHAT_API_PERS", alias="GIGACHAT_SCOPE")
    gigachat_verify_ssl: bool = Field(default=True, alias="GIGACHAT_VERIFY_SSL")

    # ─── Эмбеддинги ───
    embedding_provider: Literal["gigachat", "local"] = Field(
        default="local", alias="EMBEDDING_PROVIDER"
    )
    local_embedding_model: str = Field(
        default="intfloat/multilingual-e5-large",
        alias="LOCAL_EMBEDDING_MODEL",
    )

    # ─── Локальная генеративная LLM (ответы в чате по документации) ───
    local_llm_model: str = Field(
        default="Qwen/Qwen2.5-0.5B-Instruct",
        alias="LOCAL_LLM_MODEL",
    )

    # ─── Telegram ───
    telegram_bot_token: str = Field(default="", alias="TELEGRAM_BOT_TOKEN")
    telegram_chat_id: str = Field(default="", alias="TELEGRAM_CHAT_ID")
    telegram_api_url: str = Field(default="https://api.telegram.org/bot", alias="TELEGRAM_API_URL")

    # ─── Наблюдаемость ───
    prometheus_url: str = Field(default="http://localhost:9090", alias="PROMETHEUS_URL")
    loki_url: str = Field(default="http://localhost:3100", alias="LOKI_URL")

    # ─── Безопасность ───
    admin_api_key: str = Field(default="change-me-in-production", alias="ADMIN_API_KEY")
    secret_key: str = Field(default="change-me-in-production-too", alias="SECRET_KEY")

    # ─── Коллектор ───
    metrics_interval_seconds: int = Field(default=30, alias="METRICS_INTERVAL_SECONDS")
    security_log_path: str = Field(default="/var/log/auth.log", alias="SECURITY_LOG_PATH")
    security_log_poll_interval: int = Field(default=10, alias="SECURITY_LOG_POLL_INTERVAL")

    # ─── Анализатор ───
    anomaly_threshold: float = Field(default=0.9, alias="ANOMALY_THRESHOLD")
    isolation_forest_contamination: float = Field(
        default=0.03, alias="ISOLATION_FOREST_CONTAMINATION"
    )
    mitre_data_path: str = Field(default="/app/data/mitre", alias="MITRE_DATA_PATH")
    llm_pattern_matching_enabled: bool = Field(default=True, alias="LLM_PATTERN_MATCHING_ENABLED")

    # ─── Агрегация событий ───
    aggregation_window_minutes: int = Field(default=30, alias="AGGREGATION_WINDOW_MINUTES")
    aggregation_min_count: int = Field(default=2, alias="AGGREGATION_MIN_COUNT")
    aggregation_max_group_size: int = Field(default=100, alias="AGGREGATION_MAX_GROUP_SIZE")

    # ─── Окружение ───
    environment: Literal["development", "staging", "production"] = Field(
        default="development", alias="ENVIRONMENT"
    )

    # ─── Производные значения ───

    @model_validator(mode="after")
    def _reject_placeholder_secrets(self) -> Settings:
        """Запрещает запуск в production с значениями-заглушками.

        Значения по умолчанию существуют, чтобы локальная разработка работала
        сразу, но их попадание в production сделало бы административный API-ключ
        публично угадываемым.
        """
        if self.environment != "production":
            return self

        insecure = [
            name
            for name, value in (
                ("ADMIN_API_KEY", self.admin_api_key),
                ("SECRET_KEY", self.secret_key),
            )
            if value.strip() in _INSECURE_DEFAULTS
        ]
        if insecure:
            raise ValueError(
                f"ENVIRONMENT=production требует реальных значений для: "
                f"{', '.join(insecure)}. Запуск с заглушками запрещён."
            )
        return self

    @property
    def database_sync_url(self) -> str:
        """Возвращает синхронный URL SQLAlchemy (psycopg2) из асинхронного."""
        return self.database_url.replace("+asyncpg", "+psycopg2")

    @property
    def chroma_url(self) -> str:
        """Возвращает HTTP-адрес ChromaDB."""
        return f"http://{self.chroma_host}:{self.chroma_port}"

    @property
    def telegram_is_configured(self) -> bool:
        """True, если заданы и токен бота, и chat_id."""
        return bool(self.telegram_bot_token and self.telegram_chat_id)

    # ─── Группированные доступоры для обратной совместимости ───
    # Существующий код обращается как ``settings.database.url``,
    # ``settings.chroma.host``, ``settings.telegram.is_configured`` и так далее.
    # Эти тонкие только-для-чтения прокси сохраняют такой стиль поверх плоских
    # полей выше.

    @property
    def database(self) -> _DatabaseView:
        """Группированный доступ к настройкам БД."""
        return _DatabaseView(self)

    @property
    def redis(self) -> _RedisView:
        """Группированный доступ к настройкам Redis."""
        return _RedisView(self)

    @property
    def gigachat(self) -> _GigaChatView:
        """Группированный доступ к настройкам GigaChat."""
        return _GigaChatView(self)

    @property
    def telegram(self) -> _TelegramView:
        """Группированный доступ к настройкам Telegram."""
        return _TelegramView(self)

    @property
    def chroma(self) -> _ChromaView:
        """Группированный доступ к настройкам ChromaDB."""
        return _ChromaView(self)

    @property
    def collector(self) -> _CollectorView:
        """Группированный доступ к настройкам коллектора."""
        return _CollectorView(self)

    @property
    def analyzer(self) -> _AnalyzerView:
        """Группированный доступ к настройкам анализатора."""
        return _AnalyzerView(self)


class _DatabaseView:
    """Только-для-чтения представление плоских настроек БД."""

    __slots__ = ("_s",)

    def __init__(self, settings: Settings) -> None:
        self._s = settings

    @property
    def url(self) -> str:
        """Асинхронный URL подключения."""
        return self._s.database_url

    @property
    def sync_url(self) -> str:
        """Синхронный URL подключения."""
        return self._s.database_sync_url

    @property
    def host(self) -> str:
        """Хост сервера БД."""
        return self._s.database_host

    @property
    def port(self) -> int:
        """Порт сервера БД."""
        return self._s.database_port

    @property
    def user(self) -> str:
        """Пользователь БД."""
        return self._s.database_user

    @property
    def password(self) -> str:
        """Пароль БД."""
        return self._s.database_password

    @property
    def name(self) -> str:
        """Имя базы данных."""
        return self._s.database_name


class _RedisView:
    """Только-для-чтения представление плоских настроек Redis."""

    __slots__ = ("_s",)

    def __init__(self, settings: Settings) -> None:
        self._s = settings

    @property
    def url(self) -> str:
        """URL подключения."""
        return self._s.redis_url

    @property
    def host(self) -> str:
        """Хост сервера."""
        return self._s.redis_host

    @property
    def port(self) -> int:
        """Порт сервера."""
        return self._s.redis_port

    @property
    def db(self) -> int:
        """Номер базы Redis."""
        return self._s.redis_db


class _GigaChatView:
    """Только-для-чтения представление плоских настроек GigaChat."""

    __slots__ = ("_s",)

    def __init__(self, settings: Settings) -> None:
        self._s = settings

    @property
    def base_url(self) -> str:
        """Базовый URL API."""
        return self._s.gigachat_base_url

    @property
    def auth_key(self) -> str:
        """Ключ авторизации (credentials)."""
        return self._s.gigachat_auth_key

    @property
    def scope(self) -> str:
        """Область доступа API."""
        return self._s.gigachat_scope

    @property
    def verify_ssl(self) -> bool:
        """Проверять ли SSL-сертификат."""
        return self._s.gigachat_verify_ssl


class _TelegramView:
    """Представление плоских настроек Telegram.

    В отличие от остальных представлений, токен и chat_id имеют сеттеры: тесты
    меняют их напрямую, чтобы проверить поведение при разной конфигурации.
    """

    __slots__ = ("_s",)

    def __init__(self, settings: Settings) -> None:
        self._s = settings

    @property
    def bot_token(self) -> str:
        """Токен бота."""
        return self._s.telegram_bot_token

    @bot_token.setter
    def bot_token(self, value: str) -> None:
        self._s.telegram_bot_token = value

    @property
    def chat_id(self) -> str:
        """Идентификатор чата получателя."""
        return self._s.telegram_chat_id

    @chat_id.setter
    def chat_id(self, value: str) -> None:
        self._s.telegram_chat_id = value

    @property
    def api_url(self) -> str:
        """Базовый URL Telegram Bot API."""
        return self._s.telegram_api_url

    @property
    def is_configured(self) -> bool:
        """True, если Telegram настроен полностью."""
        return self._s.telegram_is_configured


class _ChromaView:
    """Только-для-чтения представление плоских настроек ChromaDB."""

    __slots__ = ("_s",)

    def __init__(self, settings: Settings) -> None:
        self._s = settings

    @property
    def host(self) -> str:
        """Хост сервера."""
        return self._s.chroma_host

    @property
    def port(self) -> int:
        """Порт сервера."""
        return self._s.chroma_port

    @property
    def url(self) -> str:
        """HTTP-адрес сервера."""
        return self._s.chroma_url


class _CollectorView:
    """Только-для-чтения представление настроек коллектора."""

    __slots__ = ("_s",)

    def __init__(self, settings: Settings) -> None:
        self._s = settings

    @property
    def metrics_interval_seconds(self) -> int:
        """Интервал сбора метрик в секундах."""
        return self._s.metrics_interval_seconds

    @property
    def security_log_path(self) -> str:
        """Путь к логу безопасности."""
        return self._s.security_log_path

    @property
    def security_log_poll_interval(self) -> int:
        """Интервал опроса лога в секундах."""
        return self._s.security_log_poll_interval


class _AnalyzerView:
    """Только-для-чтения представление настроек анализатора."""

    __slots__ = ("_s",)

    def __init__(self, settings: Settings) -> None:
        self._s = settings

    @property
    def anomaly_threshold(self) -> float:
        """Порог срабатывания детектора аномалий."""
        return self._s.anomaly_threshold

    @property
    def isolation_forest_contamination(self) -> float:
        """Ожидаемая доля аномалий для Isolation Forest."""
        return self._s.isolation_forest_contamination

    @property
    def mitre_data_path(self) -> str:
        """Путь к данным MITRE ATT&CK."""
        return self._s.mitre_data_path
