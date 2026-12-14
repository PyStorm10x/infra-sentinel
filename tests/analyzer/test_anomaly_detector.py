"""Unit-тесты для детектора аномалий (Этап 3)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from infra_sentinel.analyzer.anomaly_detector import ANOMALY_METRICS, AnomalyDetector
from infra_sentinel.core.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(environment="development")


@pytest.fixture
def detector(settings: Settings) -> AnomalyDetector:
    return AnomalyDetector(settings)


def _make_metric(metric_name: str, value: float, ts: datetime) -> MagicMock:
    """Создаёт мок объекта Metric с фиксированным timestamp."""
    m = MagicMock()
    m.metric_name = metric_name
    m.value = value
    m.timestamp = ts
    m.id = 1
    return m


def _make_async_session_mock(metrics: list) -> tuple[AsyncMock, AsyncMock]:
    """Создаёт мок async сессии с результатом запроса."""
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = metrics
    mock_session.execute = AsyncMock(return_value=mock_result)
    return mock_session, mock_result


def test_detector_initialization(detector: AnomalyDetector) -> None:
    """Детектор инициализируется с правильными настройками."""
    assert detector.settings is not None
    assert detector._running is False
    assert detector._model is None
    assert detector._model_trained is False


@patch("infra_sentinel.analyzer.anomaly_detector.IsolationForest")
@pytest.mark.asyncio
async def test_train_model_with_enough_data(
    mock_if: MagicMock,
    detector: AnomalyDetector,
) -> None:
    """Обучение модели на достаточном количестве данных (50+ записей)."""
    mock_model = MagicMock()
    mock_if.return_value = mock_model

    # Создаём 60 метрик: 15 временных меток x 4 типа метрик
    now = datetime.now(UTC)
    metrics = []
    for i in range(15):
        ts = now - timedelta(minutes=i)
        metrics.append(_make_metric("cpu.percent", 50.0 + i, ts))
        metrics.append(_make_metric("memory.percent", 60.0 + i, ts))
        metrics.append(_make_metric("network.bytes_sent", 1000.0 + i * 10, ts))
        metrics.append(_make_metric("network.bytes_recv", 2000.0 + i * 10, ts))

    mock_session, _ = _make_async_session_mock(metrics)

    result = await detector._train_model(mock_session)

    assert result is True
    assert detector._model_trained is True
    assert detector._model is mock_model
    mock_model.fit.assert_called_once()
    # Проверяем, что fit вызван с матрицей 15x4
    call_args = mock_model.fit.call_args[0][0]
    assert call_args.shape == (15, 4)


@patch("infra_sentinel.analyzer.anomaly_detector.IsolationForest")
@pytest.mark.asyncio
async def test_train_model_insufficient_data(
    mock_if: MagicMock,
    detector: AnomalyDetector,
) -> None:
    """Обучение модели с недостаточным количеством данных (< 50)."""
    mock_model = MagicMock()
    mock_if.return_value = mock_model

    # Только 28 метрик (меньше 50)
    now = datetime.now(UTC)
    metrics = []
    for i in range(7):
        ts = now - timedelta(minutes=i)
        metrics.append(_make_metric("cpu.percent", 50.0, ts))
        metrics.append(_make_metric("memory.percent", 60.0, ts))
        metrics.append(_make_metric("network.bytes_sent", 1000.0, ts))
        metrics.append(_make_metric("network.bytes_recv", 2000.0, ts))

    mock_session, _ = _make_async_session_mock(metrics)

    result = await detector._train_model(mock_session)

    assert result is False
    assert detector._model_trained is False
    mock_model.fit.assert_not_called()


@patch("infra_sentinel.analyzer.anomaly_detector.IsolationForest")
@pytest.mark.asyncio
async def test_check_anomalies_detects_high_cpu(
    mock_if: MagicMock,
    detector: AnomalyDetector,
) -> None:
    """Детекция аномалии при высоком значении CPU."""
    # Обучаем модель на нормальных данных
    mock_model = MagicMock()
    mock_model.predict.return_value = np.array([-1])  # аномалия
    mock_model.score_samples.return_value = np.array([-0.5])
    mock_if.return_value = mock_model
    detector._model = mock_model
    detector._model_trained = True

    # Последние метрики: высокий CPU, нормальная память
    now = datetime.now(UTC)
    metrics = [
        _make_metric("cpu.percent", 95.0, now - timedelta(minutes=1)),
        _make_metric("memory.percent", 40.0, now - timedelta(minutes=1)),
        _make_metric("network.bytes_sent", 1000.0, now - timedelta(minutes=1)),
        _make_metric("network.bytes_recv", 2000.0, now - timedelta(minutes=1)),
    ]

    mock_session, _ = _make_async_session_mock(metrics)

    # Мокаем _session_factory для использования той же сессии
    mock_session_factory_ctx = AsyncMock()
    mock_session_factory_ctx.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_factory_ctx.__aexit__ = AsyncMock(return_value=None)
    detector._session_factory = MagicMock(return_value=mock_session_factory_ctx)

    await detector._check_anomalies(mock_session)

    # Проверяем, что аномалия была сохранена
    mock_session.add.assert_called()
    added_obj = mock_session.add.call_args[0][0]
    assert added_obj.metric_name == "cpu.percent"
    assert added_obj.value == 95.0
    assert added_obj.score == 0.5
    assert "cpu.percent" in added_obj.description
    mock_session.commit.assert_awaited()


@patch("infra_sentinel.analyzer.anomaly_detector.IsolationForest")
@pytest.mark.asyncio
async def test_check_anomalies_no_anomaly(
    mock_if: MagicMock,
    detector: AnomalyDetector,
) -> None:
    """Нет аномалии когда значения в норме."""
    mock_model = MagicMock()
    mock_model.predict.return_value = np.array([1])  # норма
    mock_if.return_value = mock_model
    detector._model = mock_model
    detector._model_trained = True

    now = datetime.now(UTC)
    metrics = [
        _make_metric("cpu.percent", 30.0, now - timedelta(minutes=1)),
        _make_metric("memory.percent", 40.0, now - timedelta(minutes=1)),
        _make_metric("network.bytes_sent", 1000.0, now - timedelta(minutes=1)),
        _make_metric("network.bytes_recv", 2000.0, now - timedelta(minutes=1)),
    ]

    mock_session, _ = _make_async_session_mock(metrics)

    mock_session_factory_ctx = AsyncMock()
    mock_session_factory_ctx.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_factory_ctx.__aexit__ = AsyncMock(return_value=None)
    detector._session_factory = MagicMock(return_value=mock_session_factory_ctx)

    await detector._check_anomalies(mock_session)

    # Аномалия не должна быть сохранена
    mock_session.add.assert_not_called()


@patch("infra_sentinel.analyzer.anomaly_detector.IsolationForest")
@pytest.mark.asyncio
async def test_check_anomalies_model_not_trained(
    mock_if: MagicMock,
    detector: AnomalyDetector,
) -> None:
    """Проверка аномалий без обученной модели не делает ничего."""
    detector._model = None
    detector._model_trained = False

    mock_session = AsyncMock()

    await detector._check_anomalies(mock_session)

    mock_session.execute.assert_not_called()
    mock_session.add.assert_not_called()


def test_anomaly_metrics_include_cpu_memory_network(detector: AnomalyDetector) -> None:
    """Набор метрик для детекции включает CPU, память и сеть."""
    assert "cpu.percent" in ANOMALY_METRICS
    assert "memory.percent" in ANOMALY_METRICS
    assert "network.bytes_sent" in ANOMALY_METRICS
    assert "network.bytes_recv" in ANOMALY_METRICS
