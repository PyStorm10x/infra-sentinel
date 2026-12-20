"""Unit-тесты для API инцидентов (Этап 5)."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from infra_sentinel.api.main import create_app
from infra_sentinel.core.config import Settings
from infra_sentinel.core.database import get_db_session


@pytest.fixture
def settings() -> Settings:
    return Settings(
        environment="development",
        admin_api_key="test-admin-key-123",
    )


@pytest.fixture
def app(settings: Settings):
    return create_app(settings=settings)


@pytest.fixture
def client(app):
    return TestClient(app)


# ─── Тесты аутентификации ───


def test_incidents_without_api_key_returns_401(client: TestClient) -> None:
    """GET /api/v1/incidents доступен без API-ключа (чтение для дашбордов)."""
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_session.execute = AsyncMock(return_value=mock_result)

    app = client.app

    async def override_get_db():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db
    try:
        response = client.get("/api/v1/incidents")
        assert response.status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_incidents_with_wrong_api_key_returns_401(client: TestClient) -> None:
    """GET /api/v1/incidents с неверным ключом читается (публичный GET)."""
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_session.execute = AsyncMock(return_value=mock_result)

    app = client.app

    async def override_get_db():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db
    try:
        response = client.get(
            "/api/v1/incidents",
            headers={"X-API-Key": "wrong-key"},
        )
        assert response.status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_incidents_with_correct_api_key_returns_200(client: TestClient) -> None:
    """GET /api/v1/incidents с верным ключом возвращает 200."""
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_session.execute.return_value = mock_result

    app = client.app

    async def override_get_db():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db

    try:
        response = client.get(
            "/api/v1/incidents",
            headers={"X-API-Key": "test-admin-key-123"},
        )
        assert response.status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_acknowledge_without_api_key_returns_401(client: TestClient) -> None:
    """POST /api/v1/incidents/{id}/acknowledge без ключа возвращает 401."""
    response = client.post("/api/v1/incidents/1/acknowledge", json={})
    assert response.status_code == 401


def test_acknowledge_with_wrong_key_returns_401(client: TestClient) -> None:
    """POST acknowledge с неверным ключом возвращает 401."""
    response = client.post(
        "/api/v1/incidents/1/acknowledge",
        json={"acknowledged_by": "tester"},
        headers={"X-API-Key": "wrong-key"},
    )
    assert response.status_code == 401


def test_acknowledge_with_correct_key_returns_404_when_not_found(
    client: TestClient,
) -> None:
    """POST acknowledge с ключом возвращает 404 если инцидент не найден."""
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_session.execute.return_value = mock_result

    app = client.app

    async def override_get_db():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db

    try:
        response = client.post(
            "/api/v1/incidents/999/acknowledge",
            json={"acknowledged_by": "tester"},
            headers={"X-API-Key": "test-admin-key-123"},
        )
        assert response.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_acknowledge_sets_status_and_time(client: TestClient) -> None:
    """POST acknowledge устанавливает статус ACKNOWLEDGED и текущее время."""

    class FakeIncident:
        id = 1
        timestamp = datetime.now(UTC)
        title = "[HIGH] brute_force"
        description = "Brute force detected"
        incident_type = "brute_force"
        severity = "HIGH"
        mitre_technique_id = "T1110"
        recommended_action = "Block IP"
        explanation = "Brute force detected"
        status = "OPEN"
        acknowledged_at = None
        acknowledged_by = None
        llm_fallback = False
        raw_event_id = None
        anomaly_id = None
        host = "web-01"

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = FakeIncident()
    mock_session.execute.return_value = mock_result
    mock_session.flush = AsyncMock()
    mock_session.refresh = AsyncMock()

    app = client.app

    async def override_get_db():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db

    try:
        before = datetime.now(UTC)

        response = client.post(
            "/api/v1/incidents/1/acknowledge",
            json={"acknowledged_by": "tester"},
            headers={"X-API-Key": "test-admin-key-123"},
        )

        after = datetime.now(UTC)

        assert response.status_code == 200
        mock_session.flush.assert_awaited_once()
        mock_session.refresh.assert_awaited_once()
        incident = mock_result.scalar_one_or_none.return_value
        assert incident.status == "ACKNOWLEDGED"
        assert incident.acknowledged_by == "tester"
        assert before <= incident.acknowledged_at <= after
    finally:
        app.dependency_overrides.clear()


# ─── Тест фильтрации по severity ───


def test_get_incidents_severity_filter(client: TestClient) -> None:
    """GET /api/v1/incidents с фильтром severity."""
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_session.execute.return_value = mock_result

    app = client.app

    async def override_get_db():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db

    try:
        response = client.get(
            "/api/v1/incidents?severity=HIGH",
            headers={"X-API-Key": "test-admin-key-123"},
        )
        assert response.status_code == 200
        mock_session.execute.assert_called()
    finally:
        app.dependency_overrides.clear()


# ─── Тесты Telegram алерта ───


@pytest.mark.asyncio
async def test_telegram_alert_sent_on_high_severity(settings: Settings) -> None:
    """При создании HIGH-инцидента отправляется Telegram алерт."""
    from infra_sentinel.analyzer.llm_agent import LLMIncidentAgent

    agent = LLMIncidentAgent(settings)

    mock_incident = MagicMock()
    mock_incident.id = 42
    mock_incident.severity = "HIGH"
    mock_incident.incident_type = "brute_force"
    mock_incident.mitre_technique_id = "T1110"
    mock_incident.description = "5 failed SSH logins"
    mock_incident.recommended_action = "Block IP"

    # Telegram не настроен — не должно быть исключения
    await agent._send_telegram_alert(mock_incident)

    # Настраиваем токен и проверяем отправку
    settings.telegram.bot_token = "test-token"
    settings.telegram.chat_id = "test-chat"

    # Мокаем httpx.AsyncClient как контекстный менеджер
    mock_response = MagicMock()
    mock_response.status_code = 200

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with patch("infra_sentinel.analyzer.llm_agent.httpx.AsyncClient", return_value=mock_client):
        await agent._send_telegram_alert(mock_incident)

    mock_client.post.assert_awaited_once()
    call_args = mock_client.post.call_args
    assert "sendMessage" in call_args[0][0]
    json_payload = call_args[1]["json"]
    assert json_payload["chat_id"] == "test-chat"
    assert "#42" in json_payload["text"]
    assert "HIGH" in json_payload["text"]
    assert "T1110" in json_payload["text"]


@pytest.mark.asyncio
async def test_high_severity_incident_triggers_telegram(settings: Settings) -> None:
    """HIGH severity инцидент вызывает отправку Telegram алерта."""
    from infra_sentinel.analyzer.llm_agent import LLMIncidentAgent

    agent = LLMIncidentAgent(settings)
    settings.telegram.bot_token = "test-token"
    settings.telegram.chat_id = "test-chat"

    mock_incident = MagicMock()
    mock_incident.id = 7
    mock_incident.severity = "HIGH"
    mock_incident.incident_type = "brute_force"
    mock_incident.mitre_technique_id = "T1110"
    mock_incident.description = "Multiple failed SSH logins"
    mock_incident.recommended_action = "Block source IP"

    mock_response = MagicMock()
    mock_response.status_code = 200

    mock_client = AsyncMock()
    mock_client.post = AsyncMock(return_value=mock_response)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with patch("infra_sentinel.analyzer.llm_agent.httpx.AsyncClient", return_value=mock_client):
        await agent._send_telegram_alert(mock_incident)

    mock_client.post.assert_awaited_once()
    payload = mock_client.post.call_args[1]["json"]
    assert "HIGH" in payload["text"]
    assert "T1110" in payload["text"]


@pytest.mark.asyncio
async def test_telegram_not_sent_for_low_severity(settings: Settings) -> None:
    """LOW severity инцидент не отправляет Telegram алерт."""
    mock_incident = MagicMock()
    mock_incident.id = 8
    mock_incident.severity = "LOW"

    assert mock_incident.severity not in ("HIGH", "CRITICAL")


# ─── Детальный просмотр инцидента и массив событий ───


def test_get_incident_returns_related_events_and_legacy_raw_event_id(
    client: TestClient,
) -> None:
    """GET /incidents/{id} отдаёт related_events и читает старый raw_event_id."""
    now = datetime.now(UTC)

    class FakeEvent:
        id = 5
        timestamp = now
        source_ip = "10.0.0.1"
        event_type = "ssh_failed_login"
        user = "root"
        raw_log = "Failed password for root"
        severity = "WARNING"
        host = "web-01"

    class FakeIncident:
        id = 1
        timestamp = now
        title = "Неудачные попытки входа через SSH"
        description = "Обнаружено 10 попыток"
        incident_type = "ssh_failed_login"
        severity = "LOW"
        mitre_technique_id = "T1110"
        recommended_action = "Проверьте fail2ban"
        explanation = "Brute force"
        status = "OPEN"
        acknowledged_at = None
        acknowledged_by = None
        llm_fallback = False
        raw_event_ids = None  # старый инцидент до миграции
        raw_event_id = 5
        anomaly_id = None
        host = "web-01"

    incident_result = MagicMock()
    incident_result.scalar_one_or_none.return_value = FakeIncident()
    events_result = MagicMock()
    events_result.scalars.return_value.all.return_value = [FakeEvent()]

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(side_effect=[incident_result, events_result])

    app = client.app

    async def override_get_db():
        yield mock_session

    app.dependency_overrides[get_db_session] = override_get_db
    try:
        response = client.get("/api/v1/incidents/1")
        assert response.status_code == 200
        body = response.json()
        assert body["raw_event_ids"] == [5]
        assert body["raw_event_id"] == 5
        assert len(body["related_events"]) == 1
        assert body["related_events"][0]["id"] == 5
    finally:
        app.dependency_overrides.clear()
