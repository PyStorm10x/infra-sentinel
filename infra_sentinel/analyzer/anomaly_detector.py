"""Детектор аномалий на Isolation Forest (библиотека scikit-learn).

Как работает Isolation Forest — объяснение без формул:

Алгоритм строит много случайных «разделителей» — представляет, будто он наугад
выбирает показатель и случайную границу между малым и большим. Точка, которая
отделяется быстро (нужно мало разрезов), — аномалия: она стоит в стороне от
основной массы данных. Точка, которую приходится колоть много раз, — норма.

Чем это хорошо для мониторинга: алгоритм не требует размеченных данных. Никто
не говорит ему «вот это взлом, а вот это нет» — он сам учится, как выглядит
обычное поведение системы, и сообщает об отклонениях.

Чем это ограничено: алгоритм видит только числа. Он не знает, что пиковая
нагрузка в 03:00 от планового резервного копирования — это норма. Поэтому
порог настраивается параметром contamination (ожидаемая доля аномалий).

Модель переобучается при каждом старте и далее работает на накопленных
данных за последние сутки.
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from datetime import UTC, datetime, timedelta

import numpy as np
from sklearn.ensemble import IsolationForest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from infra_sentinel.collector import metrics_export as exp
from infra_sentinel.core.config import Settings
from infra_sentinel.core.database import get_session_factory
from infra_sentinel.core.models import Anomaly, Metric

logger = logging.getLogger("infra-sentinel.analyzer.anomaly")

# Какие метрики участвуют в поиске аномалий.
#
# Порядок в списках ниже (feature_map.get(...)) важнее, чем кажется: он задаёт
# порядок колонок в матрице признаков. Если добавить метрику в одно место и не
# добавить в другое, модель обучется на одном наборе колонок, а проверять будет
# другой — и результаты станут неверными. См. раздел «Adding a rule» в README.
ANOMALY_METRICS = {"cpu.percent", "memory.percent", "network.bytes_sent", "network.bytes_recv"}


class AnomalyDetector:
    """Обнаруживает аномалии в метриках с помощью Isolation Forest."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._running = False
        self._session_factory = get_session_factory()
        # Модель появляется только после успешного обучения. До этого момента
        # проверка аномалий просто не выполняется.
        self._model: IsolationForest | None = None
        self._model_trained = False

    async def _train_model(self, session: AsyncSession) -> bool:
        """Обучить модель на данных за последние сутки.

        Возвращает True, если обучение прошло и модель готова к работе,
        и False, если данных оказалось недостаточно.
        """
        cutoff = datetime.now(UTC) - timedelta(hours=24)

        result = await session.execute(
            select(Metric)
            .where(
                Metric.metric_name.in_(ANOMALY_METRICS),
                Metric.timestamp >= cutoff,
            )
            .order_by(Metric.timestamp)
        )
        metrics = result.scalars().all()

        # Порог в 50 записей выбран как минимально осмысленный объём: на 10
        # точках алгоритм выучит шум вместо поведения системы.
        if len(metrics) < 50:
            logger.warning(
                "Not enough data for training (%d records). Need at least 50.",
                len(metrics),
            )
            return False

        # Метрики хранятся по одной на строку, а модели нужен «снимок системы
        # целиком». Поэтому записи группируются по времени: все показатели,
        # собранные в один момент, становятся одной строкой матрицы.
        timestamp_groups: dict[datetime, dict[str, float]] = defaultdict(dict)
        for m in metrics:
            ts = m.timestamp
            timestamp_groups[ts][m.metric_name] = m.value

        # Матрица признаков: одна строка — один момент времени, колонки —
        # [cpu_percent, mem_percent, net_sent, net_recv].
        features = []
        for ts in sorted(timestamp_groups.keys()):
            feature_map = timestamp_groups[ts]
            features.append(
                [
                    feature_map.get("cpu.percent", 0),
                    feature_map.get("memory.percent", 0),
                    feature_map.get("network.bytes_sent", 0),
                    feature_map.get("network.bytes_recv", 0),
                ]
            )

        # Имя X — соглашение scikit-learn для матрицы признаков, не опечатка.
        X = np.array(features)  # noqa: N806

        contamination = self.settings.analyzer.isolation_forest_contamination
        self._model = IsolationForest(
            # contamination — ожидаемая доля аномалий в данных. 0.05 означает
            # «считаем аномалиями примерно 5 из 100 наблюдений».
            contamination=contamination,
            # 100 деревьев: больше — точнее, но заметно дороже по времени.
            n_estimators=100,
            # Фиксированное зерно генератора случайных чисел, чтобы обучение
            # было воспроизводимым: два запуска на одних данных дают одну модель.
            random_state=42,
            # n_jobs=-1 — использовать все доступные ядра процессора.
            n_jobs=-1,
        )
        self._model.fit(X)
        self._model_trained = True
        logger.info(
            "Isolation Forest trained on %d samples, contamination=%.2f",
            len(features),
            contamination,
        )
        return True

    async def _check_anomalies(self, session: AsyncSession):
        """Проверить последние метрики по обученной модели.

        Молча выходит, если модель ещё не обучена: сообщать об этом нечего,
        а обучение произойдёт в основном цикле.
        """
        if not self._model_trained or self._model is None:
            return

        # Берём только свежие значения — за последние 5 минут. Старые записи
        # не нужны: они уже были проверены на предыдущих итерациях.
        cutoff = datetime.now(UTC) - timedelta(minutes=5)
        result = await session.execute(
            select(Metric)
            .where(
                Metric.metric_name.in_(ANOMALY_METRICS),
                Metric.timestamp >= cutoff,
            )
            .order_by(Metric.timestamp.desc())
        )
        metrics = result.scalars().all()

        if not metrics:
            return

        # Записи идут от свежих к старым, поэтому первое вхождение имени метрики
        # и есть её последнее значение.
        latest_by_metric: dict[str, Metric] = {}
        for m in metrics:
            if m.metric_name not in latest_by_metric:
                latest_by_metric[m.metric_name] = m

        feature_map = {name: m.value for name, m in latest_by_metric.items()}

        # Порядок колонок должен совпадать с порядком в _train_model.
        X_new = np.array(  # noqa: N806
            [
                [
                    feature_map.get("cpu.percent", 0),
                    feature_map.get("memory.percent", 0),
                    feature_map.get("network.bytes_sent", 0),
                    feature_map.get("network.bytes_recv", 0),
                ]
            ]
        )

        # predict возвращает метку: -1 — аномалия, 1 — норма.
        predictions = self._model.predict(X_new)
        # score_samples возвращает оценку «непохожести»: чем больше значение
        # по модулю, тем сильнее наблюдение выбивается из общей картины.
        scores = self._model.score_samples(X_new)

        if predictions[0] == -1:
            # Аномалия обнаружена. abs() нужен, потому что score_samples отдаёт
            # отрицательные числа, а в базу их удобно писать положительными.
            anomaly_score = abs(float(scores[0]))

            # Модель говорит «наблюдение аномально», но не говорит, какая именно
            # метрика виновата. Поэтому выбирается та из CPU/памяти, что выше —
            # они дают человеку понятную причину для разбора.
            metric_name = max(
                ("cpu.percent", "memory.percent"),
                key=lambda k: feature_map.get(k, 0),
            )

            anomaly = Anomaly(
                metric_name=metric_name,
                value=feature_map.get(metric_name, 0),
                host=latest_by_metric[metric_name].host,
                # TODO: считать ожидаемое значение как среднее из обучающей
                # выборки, а не писать константу. Сейчас поле не используется
                # при разборе инцидента.
                expected_value=50.0,
                score=anomaly_score,
                description=(
                    f"Anomaly detected: {metric_name} = {feature_map.get(metric_name, 0):.1f}, "
                    f"isolation score = {anomaly_score:.4f}"
                ),
            )
            session.add(anomaly)
            await session.commit()
            exp.ANOMALIES_TOTAL.labels(metric_name=metric_name, host=anomaly.host).inc()
            logger.warning(
                "ANOMALY DETECTED: %s = %.1f, score = %.4f",
                metric_name,
                feature_map.get(metric_name, 0),
                anomaly_score,
            )

    async def _train_loop(self, session: AsyncSession):
        """Обучить модель.

        Вынесено в отдельный метод, чтобы переобучение можно было вызывать
        из любого места основного цикла.
        """
        await self._train_model(session)

    async def run(self):
        """Основной цикл детектора: обучение, затем проверка по расписанию."""
        self._running = True
        logger.info("AnomalyDetector started")

        # Начальное обучение до начала проверок: без модели сравнивать
        # не с чем.
        async with self._session_factory() as session:
            await self._train_loop(session)

        # Основной цикл.
        while self._running:
            try:
                async with self._session_factory() as session:
                    await self._check_anomalies(session)
                    # Если данных для обучения не хватило, попробуем снова
                    # на следующем круге — за это время накопится ещё записей.
                    if not self._model_trained:
                        await self._train_loop(session)
            except Exception:
                # Ошибка одного прохода не должна останавливать детектор:
                # логируем с трассировкой и продолжаем по расписанию.
                logger.exception("Error in anomaly detection cycle")

            # Проверка каждые 5 минут. Реже — пропустим всплеск, чаще —
            # накрутим записи об аномалиях на одном и том же отклонении.
            await asyncio.sleep(300)

    def stop(self):
        """Остановить детектор. Цикл завершится на следующей итерации."""
        self._running = False
        logger.info("AnomalyDetector stopping...")
