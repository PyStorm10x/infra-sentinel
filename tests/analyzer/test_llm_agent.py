"""Unit-тесты для LLM-агента анализа инцидентов (Этап 4)."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import ValidationError

from infra_sentinel.analyzer import llm_agent as llm_agent_module
from infra_sentinel.analyzer.llm_agent import (
    FALLBACK_INCIDENT,
    MITRE_TECHNIQUES,
    LLMIncidentAgent,
)
from infra_sentinel.api.schemas import LLMAnalysisResult
from infra_sentinel.core.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(environment="development")


@pytest.fixture
def agent(settings: Settings) -> LLMIncidentAgent:
    return LLMIncidentAgent(settings)


# ─── Pydantic Schema Validation ───


def test_llm_analysis_result_valid() -> None:
    """Pydantic схема принимает валидный JSON с техникой T1110."""
    data = {
        "incident_type": "brute_force",
        "severity": "HIGH",
        "mitre_technique_id": "T1110",
        "recommended_action": "Block the source IP and enforce account lockout policy.",
        "explanation": "5 failed SSH logins from same IP indicate brute force attack.",
    }
    result = LLMAnalysisResult.model_validate(data)
    assert result.incident_type == "brute_force"
    assert result.severity == "HIGH"
    assert result.mitre_technique_id == "T1110"
    assert "Block" in result.recommended_action


def test_llm_analysis_result_invalid_severity() -> None:
    """Pydantic схема отклоняет неверный severity."""
    data = {
        "incident_type": "brute_force",
        "severity": "INVALID",
        "mitre_technique_id": "T1110",
        "recommended_action": "Block IP",
        "explanation": "Test",
    }
    with pytest.raises(ValidationError):
        LLMAnalysisResult.model_validate(data)


def test_llm_analysis_result_json_roundtrip() -> None:
    """Pydantic схема поддерживает model_validate_json."""
    json_str = '{"incident_type": "brute_force", "severity": "CRITICAL", "mitre_technique_id": "T1110", "recommended_action": "Block IP", "explanation": "Brute force detected"}'
    result = LLMAnalysisResult.model_validate_json(json_str)
    assert result.severity == "CRITICAL"


# ─── Fallback ───


def test_fallback_incident_structure() -> None:
    """Fallback инцидент имеет правильную структуру."""
    assert FALLBACK_INCIDENT["incident_type"] == "unclassified"
    assert FALLBACK_INCIDENT["severity"] == "MEDIUM"
    assert FALLBACK_INCIDENT["mitre_technique_id"] == "unknown"
    assert "Проверьте" in FALLBACK_INCIDENT["recommended_action"]
    assert "недоступен" in FALLBACK_INCIDENT["explanation"]


# ─── Agent Initialization ───


def test_agent_initialization(agent: LLMIncidentAgent) -> None:
    """Агент инициализируется с правильными настройками."""
    assert agent.settings is not None
    assert agent._running is False
    assert agent._chroma_client is None
    assert agent._rag_initialized is False


# ─── MITRE Techniques ───


def test_mitre_techniques_include_t1110() -> None:
    """Список техник MITRE включает T1110 (Brute Force)."""
    technique_ids = {t["technique_id"] for t in MITRE_TECHNIQUES}
    assert "T1110" in technique_ids

    t1110 = next(t for t in MITRE_TECHNIQUES if t["technique_id"] == "T1110")
    assert t1110["technique_name"] == "Brute Force"
    assert t1110["tactic"] == "Credential Access"


def test_mitre_techniques_have_required_fields() -> None:
    """Каждая техника MITRE имеет все обязательные поля."""
    for technique in MITRE_TECHNIQUES:
        assert "technique_id" in technique
        assert "technique_name" in technique
        assert "tactic" in technique
        assert "description" in technique
        assert len(technique["description"]) > 50


# ─── RAG Initialization (mocked) ───


@pytest.mark.asyncio
async def test_initialize_rag_already_initialized(agent: LLMIncidentAgent) -> None:
    """Повторная инициализация RAG не делает повторной вставки."""
    agent._rag_initialized = True
    await agent.initialize_rag()
    assert agent._rag_initialized is True


@pytest.mark.asyncio
async def test_initialize_rag_seeds_techniques(agent: LLMIncidentAgent) -> None:
    """RAG инициализация загружает техники в ChromaDB."""
    mock_client = MagicMock()
    mock_collection = MagicMock()
    mock_collection.count.return_value = 0  # пустая коллекция
    mock_client.get_or_create_collection.return_value = mock_collection

    with (
        patch.object(agent, "_get_chroma_client", return_value=mock_client),
        patch.object(
            agent,
            "_get_gigachat_embeddings",
            return_value=[[0.1] * 1024] * len(MITRE_TECHNIQUES),
        ),
    ):
        await agent.initialize_rag()

    assert agent._rag_initialized is True
    mock_collection.add.assert_called_once()
    # Проверяем, что все 10 техник добавлены
    call_kwargs = mock_collection.add.call_args[1]
    assert len(call_kwargs["ids"]) == len(MITRE_TECHNIQUES)
    assert "T1110" in call_kwargs["ids"]


@pytest.mark.asyncio
async def test_initialize_rag_skips_if_not_empty(agent: LLMIncidentAgent) -> None:
    """RAG не загружается повторно если коллекция не пуста."""
    mock_client = MagicMock()
    mock_collection = MagicMock()
    mock_collection.count.return_value = 5  # уже есть данные
    mock_client.get_or_create_collection.return_value = mock_collection

    with patch.object(agent, "_get_chroma_client", return_value=mock_client):
        await agent.initialize_rag()

    assert agent._rag_initialized is True
    mock_collection.add.assert_not_called()


# ─── RAG Search (mocked) ───


@pytest.mark.asyncio
async def test_search_mitre_rag_returns_techniques(agent: LLMIncidentAgent) -> None:
    """Поиск в RAG возвращает релевантные техники."""
    agent._rag_initialized = True
    mock_client = MagicMock()
    mock_collection = MagicMock()
    mock_collection.query.return_value = {
        "ids": [["T1110", "T1078", "T1021"]],
        "documents": [
            ["Brute force description", "Valid accounts description", "Remote services description"]
        ],
        "metadatas": [
            [{"name": "Brute Force", "tactic": "Credential Access", "technique_id": "T1110"}],
            [{"name": "Valid Accounts", "tactic": "Initial Access", "technique_id": "T1078"}],
            [{"name": "Remote Services", "tactic": "Lateral Movement", "technique_id": "T1021"}],
        ],
        "distances": [[0.1, 0.3, 0.5]],
    }
    mock_client.get_or_create_collection.return_value = mock_collection

    with (
        patch.object(agent, "_get_chroma_client", return_value=mock_client),
        patch.object(agent, "_get_gigachat_embeddings", return_value=[[0.1] * 1024]),
    ):
        results = await agent._search_mitre_rag(None, "failed ssh login", top_k=3)

    assert len(results) == 3
    assert results[0]["id"] == "T1110"
    assert results[0]["name"] == "Brute Force"
    assert results[0]["tactic"] == "Credential Access"


@pytest.mark.asyncio
async def test_search_mitre_rag_returns_empty_on_error(agent: LLMIncidentAgent) -> None:
    """При ошибке RAG возвращается пустой список."""
    agent._rag_initialized = True
    mock_client = MagicMock()
    mock_client.get_or_create_collection.side_effect = Exception("Connection refused")

    with patch.object(agent, "_get_chroma_client", return_value=mock_client):
        results = await agent._search_mitre_rag(None, "test query", top_k=3)

    assert results == []


# ─── LLM Analysis (mocked GigaChat at module level) ───


@pytest.mark.asyncio
async def test_analyze_with_llm_valid_response(agent: LLMIncidentAgent) -> None:
    """LLM возвращает валидный JSON с техникой T1110."""
    mock_response = MagicMock()
    mock_choice = MagicMock()
    mock_choice.message.content = '{"incident_type": "brute_force", "severity": "HIGH", "mitre_technique_id": "T1110", "recommended_action": "Block source IP", "explanation": "Multiple failed logins"}'
    mock_response.choices = [mock_choice]

    mock_chat_instance = MagicMock()
    # GigaChat().chat({"messages": [...]}) возвращает объект ответа с choices
    mock_chat_instance.chat.return_value = mock_response

    # Патчим GigaChat на уровне модуля gigachat, так как импорт происходит внутри функции
    with patch("gigachat.GigaChat", return_value=mock_chat_instance):
        result = await agent._analyze_with_llm(
            "5 failed SSH logins from 192.168.1.100",
            [
                {
                    "id": "T1110",
                    "name": "Brute Force",
                    "description": "Brute force attack",
                    "tactic": "Credential Access",
                }
            ],
        )

    assert result["incident_type"] == "brute_force"
    assert result["severity"] == "HIGH"
    assert result["mitre_technique_id"] == "T1110"
    assert result["recommended_action"] == "Block source IP"


@pytest.mark.asyncio
async def test_analyze_with_llm_returns_fallback_on_error(agent: LLMIncidentAgent) -> None:
    """При ошибке LLM возвращается fallback инцидент."""
    with patch("gigachat.GigaChat", side_effect=Exception("API error")):
        result = await agent._analyze_with_llm("test event", [])

    assert result["incident_type"] == "unclassified"
    assert result["severity"] == "MEDIUM"
    assert result["mitre_technique_id"] == "unknown"


# ─── Incident Creation (mocked) ───


@pytest.mark.asyncio
async def test_create_incident_saves_to_database(agent: LLMIncidentAgent) -> None:
    """Инцидент сохраняется в БД через сессию."""
    mock_session = AsyncMock()
    mock_session.add = AsyncMock()
    mock_session.commit = AsyncMock()
    mock_session.refresh = AsyncMock()

    analysis = {
        "incident_type": "brute_force",
        "severity": "HIGH",
        "mitre_technique_id": "T1110",
        "recommended_action": "Block IP",
        "explanation": "Brute force detected",
    }

    mock_event = MagicMock()
    mock_event.id = 42

    incident = await agent._create_incident(mock_session, analysis, source_event=mock_event)

    mock_session.add.assert_called_once()
    mock_session.commit.assert_awaited_once()
    mock_session.refresh.assert_awaited_once()
    assert incident.incident_type == "brute_force"
    assert incident.severity == "HIGH"
    assert incident.mitre_technique_id == "T1110"
    assert incident.raw_event_id == 42
    assert incident.llm_fallback is False


@pytest.mark.asyncio
async def test_create_incident_fallback_marks_llm_fallback(agent: LLMIncidentAgent) -> None:
    """Fallback анализ помечается как llm_fallback=True."""
    mock_session = AsyncMock()
    mock_session.add = AsyncMock()
    mock_session.commit = AsyncMock()
    mock_session.refresh = AsyncMock()

    analysis = dict(FALLBACK_INCIDENT)  # incident_type = "unclassified"

    incident = await agent._create_incident(mock_session, analysis)

    assert incident.llm_fallback is True


# ─── Telegram Alert (mocked) ───


@pytest.mark.asyncio
async def test_send_telegram_alert_not_configured(agent: LLMIncidentAgent) -> None:
    """Telegram алерт не отправляется если не настроен."""
    mock_incident = MagicMock()
    mock_incident.id = 1
    mock_incident.severity = "HIGH"

    # is_configured возвращает False по умолчанию (пустой токен)
    await agent._send_telegram_alert(mock_incident)
    # Просто проверяем, что нет исключения


@pytest.mark.asyncio
async def test_process_security_event_creates_incident(agent: LLMIncidentAgent) -> None:
    """process_security_event создаёт инцидент из события безопасности."""
    mock_event = MagicMock(spec=["id", "event_type", "raw_log", "source_ip"])
    mock_event.id = 99
    mock_event.event_type = "ssh_failed_login"
    mock_event.raw_log = "Failed password for root from 192.168.1.100"
    mock_event.source_ip = None
    # Проверяем старый путь через LLM.
    agent.settings.llm_pattern_matching_enabled = False

    # Мокаем все зависимости
    mock_session = AsyncMock()
    mock_session.add = AsyncMock()
    mock_session.commit = AsyncMock()
    mock_session.refresh = AsyncMock()

    mock_session_factory_ctx = AsyncMock()
    mock_session_factory_ctx.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_factory_ctx.__aexit__ = AsyncMock(return_value=None)
    agent._session_factory = MagicMock(return_value=mock_session_factory_ctx)

    with (
        patch.object(
            agent,
            "_search_mitre_rag",
            return_value=[
                {
                    "id": "T1110",
                    "name": "Brute Force",
                    "description": "...",
                    "tactic": "Credential Access",
                }
            ],
        ),
        patch.object(
            agent,
            "_analyze_with_llm",
            return_value={
                "incident_type": "brute_force",
                "severity": "HIGH",
                "mitre_technique_id": "T1110",
                "recommended_action": "Block IP",
                "explanation": "Brute force detected",
            },
        ),
        patch.object(agent, "_send_telegram_alert", new_callable=AsyncMock),
    ):
        await agent.process_security_event(mock_event)

    mock_session.add.assert_called_once()
    mock_session.commit.assert_awaited_once()


# ─── Run loop: identifies unprocessed events ───


@pytest.mark.asyncio
async def test_run_finds_events_without_incidents(agent: LLMIncidentAgent) -> None:
    """Цикл run() ищет события без инцидентов и останавливается после одной итерации."""
    mock_event = MagicMock(spec=["id", "event_type", "raw_log", "timestamp"])
    mock_event.id = 1
    mock_event.event_type = "ssh_failed_login"
    mock_event.raw_log = "test"

    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [mock_event]
    mock_result.scalar.return_value = 0  # адаптивное окно: нет свежих WARNING-событий
    mock_session.execute = AsyncMock(return_value=mock_result)

    mock_session_factory_ctx = AsyncMock()
    mock_session_factory_ctx.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_factory_ctx.__aexit__ = AsyncMock(return_value=None)
    agent._session_factory = MagicMock(return_value=mock_session_factory_ctx)

    # Запускаем run, но останавливаем после первой итерации через side_effect
    original_running = agent._running
    agent._running = True

    # Цикл run() ждёт _wakeup с таймаутом: останавливаем его на первом ожидании
    async def fake_wait_for(awaitable, timeout=None):
        agent._running = False
        awaitable.close()
        return None

    with (
        patch.object(agent, "_listen_for_events", new_callable=AsyncMock),
        patch.object(agent, "process_security_event", new_callable=AsyncMock) as mock_process,
        patch.object(agent, "process_anomaly", new_callable=AsyncMock),
        patch("asyncio.wait_for", side_effect=fake_wait_for),
    ):
        await agent.run()

    mock_process.assert_called_once_with(mock_event)
    agent._running = original_running


# ─── Anomaly Processing ───


@pytest.mark.asyncio
async def test_process_anomaly_creates_incident(agent: LLMIncidentAgent) -> None:
    """process_anomaly создаёт инцидент из аномалии метрик."""
    mock_anomaly = MagicMock(spec=["id", "metric_name", "value", "score", "description"])
    mock_anomaly.id = 7
    mock_anomaly.metric_name = "cpu.percent"
    mock_anomaly.value = 95.0
    mock_anomaly.score = 0.85
    mock_anomaly.description = None

    mock_session = AsyncMock()
    mock_session.add = AsyncMock()
    mock_session.commit = AsyncMock()
    mock_session.refresh = AsyncMock()

    mock_session_factory_ctx = AsyncMock()
    mock_session_factory_ctx.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_factory_ctx.__aexit__ = AsyncMock(return_value=None)
    agent._session_factory = MagicMock(return_value=mock_session_factory_ctx)

    with (
        patch.object(agent, "_search_mitre_rag", return_value=[]),
        patch.object(
            agent,
            "_analyze_with_llm",
            return_value={
                "incident_type": "resource_exhaustion",
                "severity": "HIGH",
                "mitre_technique_id": "T1499",
                "recommended_action": "Scale resources or kill offending process",
                "explanation": "CPU anomaly detected",
            },
        ),
        patch.object(agent, "_send_telegram_alert", new_callable=AsyncMock),
    ):
        await agent.process_anomaly(mock_anomaly)

    mock_session.add.assert_called_once()
    added_incident = mock_session.add.call_args[0][0]
    assert added_incident.anomaly_id == 7
    assert added_incident.mitre_technique_id == "T1499"


# ─── Детерминированные правила (снижение расхода токенов) ───


def test_try_pattern_match_known_type(agent: LLMIncidentAgent) -> None:
    """Известный тип события возвращается без LLM."""
    result = agent._try_pattern_match("ssh_failed_login", 5, "1.2.3.4")
    assert result is not None
    assert result["mitre_technique_id"] == "T1110"
    assert result["severity"] == "LOW"
    assert "5" in result["description"]
    assert "1.2.3.4" in result["description"]
    assert result["llm_fallback"] is False


def test_try_pattern_match_unknown_type(agent: LLMIncidentAgent) -> None:
    """Неизвестный тип возвращает None — нужен LLM."""
    result = agent._try_pattern_match("weird_new_event", 3, "1.2.3.4")
    assert result is None


def test_try_pattern_match_disabled(agent: LLMIncidentAgent) -> None:
    """При выключенном флаге всегда None — старое поведение."""
    agent.settings.llm_pattern_matching_enabled = False
    result = agent._try_pattern_match("ssh_failed_login", 5, "1.2.3.4")
    assert result is None


@pytest.mark.asyncio
async def test_process_aggregated_event_uses_pattern(
    agent: LLMIncidentAgent,
) -> None:
    """Агрегированное SSH-событие не вызывает LLM."""
    mock_session = AsyncMock()
    with (
        patch.object(agent, "_create_incident_from_pattern", new=AsyncMock()) as create,
        patch.object(agent, "_analyze_with_llm", new=AsyncMock()) as llm,
    ):
        await agent.process_aggregated_event(
            mock_session,
            event_type="ssh_failed_login",
            event_ids=[1, 2, 3],
            source_ips=["1.2.3.4", "5.6.7.8"],
            count=10,
            first_timestamp=datetime.now(UTC),
        )
        create.assert_awaited_once()
        llm.assert_not_awaited()


@pytest.mark.asyncio
async def test_aggregation_groups_by_event_type_not_ip(
    agent: LLMIncidentAgent,
) -> None:
    """События с разных IP, но одного типа — один инцидент."""
    mock_session = AsyncMock()
    with patch.object(agent, "_create_incident_from_pattern", new=AsyncMock()) as create:
        await agent.process_aggregated_event(
            mock_session,
            event_type="ssh_failed_login",
            event_ids=[1, 2, 3],
            source_ips=["1.1.1.1", "2.2.2.2", "3.3.3.3"],
            count=3,
            first_timestamp=datetime.now(UTC),
        )
        create.assert_awaited_once()
        # Проверить, что передан массив из 3 IP и 3 ID событий
        call_args = create.call_args
        assert len(call_args[0][3]) == 3  # source_ips
        assert len(call_args[0][2]) == 3  # event_ids


def test_format_ips_limits_long_list() -> None:
    """Список из многих IP сокращается до первых трёх с остатком."""
    agent = LLMIncidentAgent(Settings(environment="development"))
    assert agent._format_ips([]) == "неизвестных IP"
    assert agent._format_ips(["1.1.1.1"]) == "1.1.1.1"
    assert agent._format_ips(["1.1.1.1", "2.2.2.2"]) == "1.1.1.1, 2.2.2.2"
    assert (
        agent._format_ips(["1.1.1.1", "2.2.2.2", "3.3.3.3", "4.4.4.4"])
        == "1.1.1.1, 2.2.2.2, 3.3.3.3 и ещё 1"
    )


# ─── Агрегация событий (снижение расхода токенов) ───


@pytest.mark.asyncio
async def test_process_aggregated_event_creates_single_incident(agent: LLMIncidentAgent) -> None:
    """Агрегированное событие создаёт один инцидент вместо N."""
    # Проверяем старый путь через LLM (без детерминированных правил).
    agent.settings.llm_pattern_matching_enabled = False

    mock_event = MagicMock(spec=["id", "event_type", "raw_log"])
    mock_event.id = 1
    mock_event.event_type = "ssh_failed_login"
    mock_event.raw_log = "Failed password for root"

    mock_session = AsyncMock()
    mock_session.get = AsyncMock(return_value=mock_event)
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None  # инцидента ещё нет
    mock_session.execute = AsyncMock(return_value=mock_result)

    mock_incident = MagicMock()
    mock_incident.id = 7
    mock_incident.severity = "HIGH"

    with (
        patch.object(agent, "_search_mitre_rag", new_callable=AsyncMock, return_value=[]),
        patch.object(
            agent,
            "_analyze_with_llm",
            new_callable=AsyncMock,
            return_value={
                "incident_type": "brute_force",
                "severity": "HIGH",
                "mitre_technique_id": "T1110",
                "recommended_action": "Block IP",
                "explanation": "Brute force detected",
            },
        ) as mock_analyze,
        patch.object(
            agent, "_create_incident", new_callable=AsyncMock, return_value=mock_incident
        ) as mock_create,
        patch.object(agent, "_send_telegram_alert", new_callable=AsyncMock),
    ):
        await agent.process_aggregated_event(
            mock_session,
            event_type="ssh_failed_login",
            event_ids=[1],
            source_ips=["192.168.1.100"],
            count=50,
            first_timestamp=datetime.now(UTC),
        )

    # LLM вызван один раз, несмотря на 50 событий
    mock_analyze.assert_awaited_once()
    mock_create.assert_awaited_once()
    create_kwargs = mock_create.call_args.kwargs
    assert "50" in create_kwargs["description"]
    assert "192.168.1.100" in create_kwargs["description"]
    assert create_kwargs["source_event"] is mock_event


@pytest.mark.asyncio
async def test_process_aggregated_event_below_min_count_uses_regular_path(
    agent: LLMIncidentAgent,
) -> None:
    """Группа меньше aggregation_min_count идёт старым путём через process_security_event."""
    mock_event = MagicMock(spec=["id", "event_type", "raw_log"])
    mock_event.id = 1
    mock_event.event_type = "ssh_failed_login"
    mock_event.raw_log = "Failed password"

    mock_session = AsyncMock()
    mock_session.get = AsyncMock(return_value=mock_event)

    with (
        patch.object(agent, "process_security_event", new_callable=AsyncMock) as mock_process,
        patch.object(agent, "_analyze_with_llm", new_callable=AsyncMock) as mock_analyze,
    ):
        await agent.process_aggregated_event(
            mock_session,
            event_type="ssh_failed_login",
            event_ids=[1],
            source_ips=["192.168.1.100"],
            count=1,  # < aggregation_min_count (2)
            first_timestamp=datetime.now(UTC),
        )

    mock_process.assert_awaited_once_with(mock_event)
    mock_analyze.assert_not_awaited()


@pytest.mark.asyncio
async def test_process_aggregated_event_skips_existing_incident(
    agent: LLMIncidentAgent,
) -> None:
    """Если инцидент для IP уже есть — LLM не вызывается."""
    # Проверяем старый путь: правило выключено, работает проверка дубликатов.
    agent.settings.llm_pattern_matching_enabled = False

    mock_event = MagicMock(spec=["id", "event_type", "raw_log"])
    mock_event.id = 1

    mock_session = AsyncMock()
    mock_session.get = AsyncMock(return_value=mock_event)
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = MagicMock()  # инцидент уже есть
    mock_session.execute = AsyncMock(return_value=mock_result)

    with (
        patch.object(agent, "_analyze_with_llm", new_callable=AsyncMock) as mock_analyze,
        patch.object(agent, "_create_incident", new_callable=AsyncMock) as mock_create,
    ):
        await agent.process_aggregated_event(
            mock_session,
            event_type="ssh_failed_login",
            event_ids=[1],
            source_ips=["192.168.1.100"],
            count=30,
            first_timestamp=datetime.now(UTC),
        )

    mock_analyze.assert_not_awaited()
    mock_create.assert_not_awaited()


@pytest.mark.asyncio
async def test_compute_adaptive_window(agent: LLMIncidentAgent) -> None:
    """Адаптивное окно выбирается по частоте событий."""
    mock_session = AsyncMock()
    mock_result = MagicMock()

    # Тест: 25 событий → окно 5 мин
    mock_result.scalar.return_value = 25
    mock_session.execute = AsyncMock(return_value=mock_result)

    window = await agent._compute_adaptive_window(mock_session)
    assert window == 5

    # Тест: 10 событий → окно 15 мин
    mock_result.scalar.return_value = 10
    window = await agent._compute_adaptive_window(mock_session)
    assert window == 15

    # Тест: 3 события → окно 30 мин
    mock_result.scalar.return_value = 3
    window = await agent._compute_adaptive_window(mock_session)
    assert window == 30

    # Тест: 0 событий → окно 60 мин
    mock_result.scalar.return_value = 0
    window = await agent._compute_adaptive_window(mock_session)
    assert window == 60


@pytest.mark.asyncio
async def test_get_aggregated_events_returns_rows(agent: LLMIncidentAgent) -> None:
    """_get_aggregated_events группирует по event_type и возвращает словари."""
    mock_row = MagicMock()
    mock_row.event_type = "ssh_failed_login"
    mock_row.source_ips = ["192.168.1.100", "10.0.0.1"]
    mock_row.event_ids = [1, 2, 3]
    mock_row.count = 50
    mock_row.first_timestamp = datetime.now(UTC)

    mock_result = MagicMock()
    mock_result.fetchall.return_value = [mock_row]
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(return_value=mock_result)

    groups = await agent._get_aggregated_events(mock_session, window_minutes=10)

    mock_session.execute.assert_awaited_once()
    assert len(groups) == 1
    assert groups[0]["event_type"] == "ssh_failed_login"
    assert groups[0]["count"] == 50
    assert groups[0]["source_ips"] == ["192.168.1.100", "10.0.0.1"]
    assert groups[0]["event_ids"] == [1, 2, 3]
    assert groups[0]["first_timestamp"] is not None


# ─── Incident audit stream (Loki-backed dashboard table) ───


def test_emit_incident_log_writes_parseable_json() -> None:
    """Инцидент уходит в отдельный логгер одной JSON-строкой.

    Grafana не умеет читать TimescaleDB напрямую, поэтому таблица инцидентов
    строится по этому потоку через Promtail. Строка должна разбираться json.loads
    и содержать поля, которые выносятся в labels.
    """
    from infra_sentinel.core.models import Incident

    incident = MagicMock(spec=Incident)
    incident.id = 42
    incident.timestamp = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    incident.severity = "HIGH"
    incident.incident_type = "brute_force"
    incident.status = "OPEN"
    incident.mitre_technique_id = "T1110"
    incident.title = "[HIGH] brute_force"
    incident.recommended_action = "Block IP"
    incident.llm_fallback = False

    with patch.object(llm_agent_module.incident_logger, "info") as mock_info:
        LLMIncidentAgent._emit_incident_log(incident)

    mock_info.assert_called_once()
    payload = json.loads(mock_info.call_args[0][0])
    assert payload["id"] == 42
    assert payload["severity"] == "HIGH"
    assert payload["incident_type"] == "brute_force"
    assert payload["status"] == "OPEN"
    assert payload["mitre_technique_id"] == "T1110"
    assert payload["timestamp"] == "2026-01-01T12:00:00+00:00"


def test_emit_incident_log_tolerates_missing_timestamp() -> None:
    """Инцидент без timestamp не должен ронять логирование."""
    from infra_sentinel.core.models import Incident

    incident = MagicMock(spec=Incident)
    incident.id = 7
    incident.timestamp = None
    incident.severity = "LOW"
    incident.incident_type = "unclassified"
    incident.status = "OPEN"
    incident.mitre_technique_id = None
    incident.title = "[LOW] unclassified"
    incident.recommended_action = None
    incident.llm_fallback = True

    with patch.object(llm_agent_module.incident_logger, "info") as mock_info:
        LLMIncidentAgent._emit_incident_log(incident)

    payload = json.loads(mock_info.call_args[0][0])
    assert payload["timestamp"] is None
    assert payload["llm_fallback"] is True


def test_create_incident_emits_audit_log(agent: LLMIncidentAgent) -> None:
    """_create_incident обязан писать в audit-поток, иначе таблица пуста."""
    from infra_sentinel.core.models import Incident

    mock_session = AsyncMock()

    def fill_fields(obj):
        # Сессия в реальных условиях заполняет id/timestamp после refresh().
        obj.id = 99
        obj.timestamp = datetime(2026, 2, 2, 10, 0, tzinfo=UTC)

    mock_session.add = MagicMock(side_effect=fill_fields)
    mock_session.refresh = AsyncMock()

    analysis = {
        "incident_type": "privilege_escalation",
        "severity": "CRITICAL",
        "mitre_technique_id": "T1068",
        "recommended_action": "Revoke credentials",
        "explanation": "Escalation detected",
    }

    with patch.object(llm_agent_module.incident_logger, "info") as mock_info:
        asyncio.run(agent._create_incident(mock_session, analysis))

    mock_info.assert_called_once()
    payload = json.loads(mock_info.call_args[0][0])
    assert payload["severity"] == "CRITICAL"
    assert payload["incident_type"] == "privilege_escalation"
    assert payload["status"] == "OPEN"
    assert Incident is not None
