"""Тесты Этапа 0: проверка конфигурации, health-check и создания приложения."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from infra_sentinel.api.main import create_app
from infra_sentinel.core.config import Settings


def test_health_check() -> None:
    """GET /health должен возвращать 200 и статус healthy."""
    settings = Settings(environment="development")
    app = create_app(settings=settings)
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["version"] == "0.1.0"


def test_create_app() -> None:
    """Приложение создаётся без ошибок."""
    settings = Settings(environment="development")
    app = create_app(settings=settings)

    assert app.title == "Infra-Sentinel"
    assert app.version == "0.1.0"

    # Health endpoint доступен
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200


# ─── Конфигурация из окружения ───
# Регрессионные тесты: pydantic-settings НЕ прокидывает обычные переменные
# окружения во вложенные BaseModel. Settings должны быть плоскими, иначе
# DATABASE_URL / CHROMA_HOST / GIGACHAT_* из .env и docker-compose молча
# игнорируются и сервисы ходят на localhost вместо имён сервисов.


def test_env_vars_are_applied(monkeypatch: pytest.MonkeyPatch) -> None:
    """Переменные окружения должны попадать в настройки."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@db:5432/sentinel")
    monkeypatch.setenv("REDIS_URL", "redis://redis:6379/0")
    monkeypatch.setenv("CHROMA_HOST", "chromadb")
    monkeypatch.setenv("CHROMA_PORT", "8000")
    monkeypatch.setenv("GIGACHAT_AUTH_KEY", "secret-key-123")
    monkeypatch.setenv("METRICS_INTERVAL_SECONDS", "42")

    settings = Settings(_env_file=None)

    assert settings.database.url == "postgresql+asyncpg://u:p@db:5432/sentinel"
    assert settings.database.sync_url == "postgresql+psycopg2://u:p@db:5432/sentinel"
    assert settings.redis.url == "redis://redis:6379/0"
    assert settings.chroma.host == "chromadb"
    assert settings.chroma.port == 8000
    assert settings.chroma.url == "http://chromadb:8000"
    assert settings.gigachat.auth_key == "secret-key-123"
    assert settings.collector.metrics_interval_seconds == 42


def test_settings_accept_kwargs_by_field_name() -> None:
    """Настройки должны приниматься по имени поля (populate_by_name)."""
    settings = Settings(_env_file=None, admin_api_key="test-admin-key-123")

    assert settings.admin_api_key == "test-admin-key-123"


def test_grouped_views_are_backwards_compatible() -> None:
    """Сгруппированный доступ (settings.database.url) продолжает работать."""
    settings = Settings(_env_file=None)

    assert settings.database.host == "localhost"
    assert settings.redis.port == 6379
    assert settings.chroma.port == 8001
    assert settings.collector.security_log_path == "/var/log/auth.log"
    assert settings.analyzer.isolation_forest_contamination == 0.03
    assert settings.telegram.is_configured is False


def test_telegram_configured_requires_both_values() -> None:
    """Telegram считается настроенным только при наличии токена и chat_id."""
    settings = Settings(_env_file=None)
    assert settings.telegram.is_configured is False

    settings.telegram.bot_token = "token"
    assert settings.telegram.is_configured is False

    settings.telegram.chat_id = "chat"
    assert settings.telegram.is_configured is True


# ─── Валидация секретов ───
# Плейсхолдеры нужны, чтобы локальная разработка работала «из коробки», но в
# production они делают ADMIN_API_KEY публично угадываемым.


def test_placeholder_secrets_allowed_in_development() -> None:
    """В development плейсхолдеры допустимы — иначе нельзя запустить локально."""
    settings = Settings(_env_file=None, environment="development")

    assert settings.admin_api_key == "change-me-in-production"


def test_placeholder_secrets_rejected_in_production() -> None:
    """В production запуск с плейсхолдерами должен падать."""
    with pytest.raises(ValueError, match="ADMIN_API_KEY"):
        Settings(_env_file=None, environment="production")


def test_real_secrets_accepted_in_production() -> None:
    """В production с реальными значениями запуск разрешён."""
    settings = Settings(
        _env_file=None,
        environment="production",
        admin_api_key="a-real-random-key",
        secret_key="another-real-random-value",
    )

    assert settings.environment == "production"
    assert settings.admin_api_key == "a-real-random-key"
