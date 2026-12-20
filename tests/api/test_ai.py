"""Тесты AI-сводки ситуации (POST /api/v1/ai/situation)."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from infra_sentinel.api.main import create_app
from infra_sentinel.core.config import Settings
from infra_sentinel.core.database import get_db_session


def _result(rows: list[tuple]) -> MagicMock:
    res = MagicMock()
    res.all.return_value = rows
    return res


def _mock_session(scope: str = "overview") -> AsyncMock:
    """Сессия с заранее подготовленными ответами на агрегатные запросы."""
    session = AsyncMock()
    session.scalar = AsyncMock(side_effect=[10, 3, 1])
    execute_results = [
        _result([("ssh_failed_login", 7), ("sudo_command", 3)]),  # events_by_type
        _result([("HIGH", 6), ("MEDIUM", 4)]),  # events_by_severity
        _result([("203.0.113.42", 5)]),  # top_ips
        _result([("HIGH", 2), ("MEDIUM", 1)]),  # incidents_by_severity
        _result([("OPEN", 2), ("ACKNOWLEDGED", 1)]),  # incidents_by_status
        _result([("SSH brute-force", "HIGH", "T1110", "OPEN")]),  # recent_incidents
        _result([("T1110", 2)]),  # top_mitre
        _result([("cpu.percent", 1, 0.62)]),  # anomalies_by_metric
    ]
    if scope in ("overview", "metrics"):
        execute_results.append(_result([("cpu.percent", 12.5, 85.0, 3.0)]))
    session.execute = AsyncMock(side_effect=execute_results)
    return session


def _make_app(with_llm_key: bool = True) -> FastAPI:
    settings = Settings(
        _env_file=None,
        environment="development",
        gigachat_auth_key="test-key" if with_llm_key else "",
    )
    application = create_app(settings=settings)

    async def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.1] * 1024 for _ in texts]

    application.state.embedder = SimpleNamespace(embed=fake_embed)
    return application


def _override_db(app: FastAPI, session: AsyncMock) -> None:
    async def override_get_db():
        yield session

    app.dependency_overrides[get_db_session] = override_get_db


def _fake_gigachat(answer: str = "Главные риски: SSH brute-force.") -> MagicMock:
    response = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=answer))]
    )
    instance = MagicMock()
    instance.chat.return_value = response
    return instance


@pytest.fixture
def chroma_docs():
    """Мок ChromaDB с двумя фрагментами документации."""
    collection = SimpleNamespace(
        query=lambda **kwargs: {
            "documents": [["Фрагмент про SSH атаки", "Фрагмент про инциденты"]],
            "metadatas": [
                [{"source": "ssh-attacks.md"}, {"source": "incident-response.md"}]
            ],
        }
    )
    with patch("chromadb.HttpClient") as mock_chroma:
        mock_chroma.return_value.get_collection.return_value = collection
        yield mock_chroma


def test_situation_validation_errors() -> None:
    app = _make_app()
    _override_db(app, _mock_session())
    client = TestClient(app)

    assert client.post("/api/v1/ai/situation", json={"hours": 0}).status_code == 422
    assert client.post("/api/v1/ai/situation", json={"hours": 500}).status_code == 422
    assert (
        client.post("/api/v1/ai/situation", json={"scope": "unknown"}).status_code
        == 422
    )


def test_situation_without_llm_key_returns_503() -> None:
    app = _make_app(with_llm_key=False)
    client = TestClient(app)
    resp = client.post("/api/v1/ai/situation", json={"scope": "overview"})
    assert resp.status_code == 503
    assert "GIGACHAT_AUTH_KEY" in resp.json()["detail"]


def test_situation_overview_returns_answer_and_sources(chroma_docs) -> None:
    app = _make_app()
    _override_db(app, _mock_session("overview"))
    client = TestClient(app)
    fake_chat = _fake_gigachat()

    with patch("gigachat.GigaChat", return_value=fake_chat):
        resp = client.post(
            "/api/v1/ai/situation",
            json={"scope": "overview", "hours": 24},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["answer"] == "Главные риски: SSH brute-force."
    assert body["scope"] == "overview"
    assert body["hours"] == 24
    assert body["model"] == "GigaChat-2"
    assert body["sources"] == ["incident-response.md", "ssh-attacks.md"]
    assert body["stats"]["events_total"] == 10
    assert body["stats"]["incidents_total"] == 3
    assert body["stats"]["anomalies_total"] == 1

    # В промпт попадают только агрегаты и RAG-фрагменты; ответ ограничен по токенам.
    payload = fake_chat.chat.call_args.args[0]
    assert payload["max_tokens"] == 500
    assert payload["messages"][0]["role"] == "system"
    user_prompt = payload["messages"][1]["content"]
    assert "Инциденты: всего 3" in user_prompt
    assert "Топ Source IP: 203.0.113.42: 5" in user_prompt
    assert "Фрагмент про SSH атаки" in user_prompt
    assert "за последние 24 ч" in user_prompt


def test_situation_events_scope_skips_metric_query(chroma_docs) -> None:
    app = _make_app()
    session = _mock_session("events")
    _override_db(app, session)
    client = TestClient(app)

    with patch("gigachat.GigaChat", return_value=_fake_gigachat()):
        resp = client.post(
            "/api/v1/ai/situation",
            json={"scope": "events", "hours": 6},
        )

    assert resp.status_code == 200
    assert "metrics" not in resp.json()["stats"]
    assert session.execute.await_count == 8


def test_situation_is_cached_between_calls(chroma_docs) -> None:
    app = _make_app()
    session = _mock_session("metrics")
    _override_db(app, session)
    client = TestClient(app)
    fake_chat = _fake_gigachat("Сводка по метрикам.")

    with patch("gigachat.GigaChat", return_value=fake_chat) as mock_cls:
        first = client.post(
            "/api/v1/ai/situation", json={"scope": "metrics", "hours": 24}
        )
        second = client.post(
            "/api/v1/ai/situation", json={"scope": "metrics", "hours": 24}
        )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["answer"] == second.json()["answer"]
    # Повторный запрос в пределах TTL не тратит токены и не ходит в БД.
    assert mock_cls.call_count == 1
    assert session.scalar.await_count == 3


def test_situation_llm_failure_returns_503(chroma_docs) -> None:
    app = _make_app()
    _override_db(app, _mock_session("overview"))
    client = TestClient(app)

    with patch("gigachat.GigaChat", side_effect=RuntimeError("boom")):
        resp = client.post("/api/v1/ai/situation", json={"scope": "overview"})

    assert resp.status_code == 503
    assert "LLM недоступен" in resp.json()["detail"]


def test_build_digest_contains_key_sections() -> None:
    from infra_sentinel.api.routers.ai import _build_digest

    stats = {
        "incidents_total": 2,
        "incidents_by_severity": [["HIGH", 1], ["LOW", 1]],
        "incidents_by_status": [["OPEN", 2]],
        "top_mitre": [["T1110", 1]],
        "recent_incidents": [
            {"title": "SSH brute-force", "severity": "HIGH", "mitre": "T1110", "status": "OPEN"}
        ],
        "events_total": 5,
        "events_by_type": [["ssh_failed_login", 5]],
        "events_by_severity": [["HIGH", 5]],
        "top_ips": [["203.0.113.42", 5]],
        "anomalies_total": 1,
        "anomalies_by_metric": [{"metric": "cpu.percent", "count": 1, "max_score": 0.5}],
        "metrics": [{"metric": "cpu.percent", "avg": 10.0, "max": 50.0, "min": 1.0}],
    }
    digest = _build_digest(stats, "overview", 24)

    assert "Период: последние 24 ч" in digest
    assert "Инциденты: всего 2" in digest
    assert "- [HIGH] SSH brute-force (OPEN, T1110)" in digest
    assert "Топ Source IP: 203.0.113.42: 5" in digest
    assert "Аномалии: всего 1" in digest
    assert "- cpu.percent: 10.0 / 50.0 / 1.0" in digest
