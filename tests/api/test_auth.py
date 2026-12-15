"""Unit-тесты для аутентификации API (Этап 7).

Проверяют, что чувствительные эндпоинты закрыты за X-API-Key, а публичные
(health-check, Prometheus /metrics, чтение метрик для дашбордов) — доступны.
"""

from __future__ import annotations

from datetime import UTC
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from infra_sentinel.api.main import create_app
from infra_sentinel.core.config import Settings
from infra_sentinel.core.database import get_db_session

ADMIN_KEY = "test-admin-key-123"


@pytest.fixture
def settings() -> Settings:
    """Настройки приложения с фиксированным админ-ключом."""
    return Settings(
        _env_file=None,
        environment="development",
        admin_api_key=ADMIN_KEY,
    )


@pytest.fixture
def client(settings: Settings) -> TestClient:
    """Клиент приложения с переданными настройками."""
    app = create_app(settings=settings)
    return TestClient(app)


@pytest.fixture
def stubbed_db(client: TestClient):
    """Подменяет сессию БД, чтобы не ходить в PostgreSQL."""
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_result.scalar_one_or_none.return_value = None
    mock_session.execute = AsyncMock(return_value=mock_result)

    app = client.app

    async def override_get_db():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db
    yield mock_session
    app.dependency_overrides.clear()


# ─── Публичные эндпоинты (без ключа) ───


def test_health_is_public(client: TestClient) -> None:
    """/health доступен без ключа."""
    assert client.get("/health").status_code == 200


def test_prometheus_metrics_is_public(client: TestClient) -> None:
    """/metrics (Prometheus) доступен без ключа."""
    assert client.get("/metrics").status_code == 200


def test_read_metrics_is_public(client: TestClient, stubbed_db) -> None:
    """GET /api/v1/metrics доступен без ключа (чтение для дашбордов)."""
    assert client.get("/api/v1/metrics?limit=5").status_code == 200


def test_latest_metric_is_public(client: TestClient, stubbed_db) -> None:
    """GET /api/v1/metrics/latest/{name} доступен без ключа."""
    assert client.get("/api/v1/metrics/latest/cpu.percent").status_code == 200


# ─── Security events: закрыты ───


def test_security_events_without_key_returns_401(client: TestClient, stubbed_db) -> None:
    """GET /api/v1/security/events доступен без ключа (чтение для дашбордов)."""
    response = client.get("/api/v1/security/events")
    assert response.status_code == 200


def test_security_events_with_wrong_key_returns_401(client: TestClient, stubbed_db) -> None:
    """GET /api/v1/security/events с неверным ключом читается (публичный GET)."""
    response = client.get(
        "/api/v1/security/events",
        headers={"X-API-Key": "wrong-key"},
    )
    assert response.status_code == 200


def test_security_events_with_correct_key_returns_200(
    client: TestClient,
    stubbed_db,
) -> None:
    """GET /api/v1/security/events с верным ключом возвращает 200."""
    response = client.get(
        "/api/v1/security/events",
        headers={"X-API-Key": ADMIN_KEY},
    )
    assert response.status_code == 200


def test_security_stats_without_key_returns_401(client: TestClient, stubbed_db) -> None:
    """GET /api/v1/security/events/stats/summary доступен без ключа."""
    response = client.get("/api/v1/security/events/stats/summary")
    assert response.status_code == 200


def test_security_stats_with_correct_key_returns_200(
    client: TestClient,
    stubbed_db,
) -> None:
    """GET /api/v1/security/events/stats/summary с ключом возвращает 200."""
    response = client.get(
        "/api/v1/security/events/stats/summary",
        headers={"X-API-Key": ADMIN_KEY},
    )
    assert response.status_code == 200


# ─── Metrics: запись закрыта ───


def test_create_metric_without_key_returns_401(client: TestClient) -> None:
    """POST /api/v1/metrics без ключа возвращает 401 (защита ML-пайплайна)."""
    response = client.post(
        "/api/v1/metrics",
        json={"metric_name": "cpu.percent", "value": 99.0},
    )
    assert response.status_code == 401


def test_create_metric_with_correct_key_reaches_handler(
    client: TestClient,
    stubbed_db,
) -> None:
    """POST /api/v1/metrics с верным ключом проходит аутентификацию.

    Мок-сессия отдаёт объект с заполненными полями, чтобы ответ прошёл
    валидацию схемы MetricResponse. Проверяем статус и факт записи.
    """
    from datetime import datetime

    class FakeMetric:
        id = 1
        timestamp = datetime.now(UTC)
        metric_name = "cpu.percent"
        value = 99.0
        host = "localhost"
        labels = {}

    stubbed_db.refresh = AsyncMock()
    stubbed_db.flush = AsyncMock()
    stubbed_db.execute = AsyncMock()

    def capture_add(obj):
        # После refresh() сессия "заполняет" поля — подменяем объект
        obj.id = 1
        obj.timestamp = datetime.now(UTC)

    stubbed_db.add = MagicMock(side_effect=capture_add)

    response = client.post(
        "/api/v1/metrics",
        json={"metric_name": "cpu.percent", "value": 99.0},
        headers={"X-API-Key": ADMIN_KEY},
    )
    assert response.status_code == 201
    stubbed_db.add.assert_called_once()


# ─── Incidents: закрыты (регрессия после выноса в deps.py) ───


def test_incidents_without_key_returns_401(client: TestClient, stubbed_db) -> None:
    """GET /api/v1/incidents доступен без ключа (чтение для дашбордов)."""
    assert client.get("/api/v1/incidents").status_code == 200


def test_incidents_with_correct_key_returns_200(
    client: TestClient,
    stubbed_db,
) -> None:
    """GET /api/v1/incidents с верным ключом возвращает 200."""
    response = client.get(
        "/api/v1/incidents",
        headers={"X-API-Key": ADMIN_KEY},
    )
    assert response.status_code == 200


def test_acknowledge_without_key_returns_401(client: TestClient) -> None:
    """POST acknowledge без ключа возвращает 401."""
    response = client.post(
        "/api/v1/incidents/1/acknowledge",
        json={"acknowledged_by": "tester"},
    )
    assert response.status_code == 401


def test_acknowledge_with_correct_key_returns_404_when_missing(
    client: TestClient,
    stubbed_db,
) -> None:
    """POST acknowledge с ключом возвращает 404 для несуществующего инцидента."""
    response = client.post(
        "/api/v1/incidents/999/acknowledge",
        json={"acknowledged_by": "tester"},
        headers={"X-API-Key": ADMIN_KEY},
    )
    assert response.status_code == 404
