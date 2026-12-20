"""ORM-модели SQLAlchemy: описание таблиц базы данных.

Каждый класс здесь — это таблица PostgreSQL. SQLAlchemy переводит их в SQL-запросы,
писать запросы вручную не нужно.

Схему таблиц создаёт скрипт ``deploy/init-db.sql`` при первом старте контейнера
PostgreSQL, а не SQLAlchemy. Здесь модели нужны для чтения и записи данных.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    """Базовый класс для всех ORM-моделей."""

    pass


class Metric(Base):
    """Замер метрики системы. Хранится в TimescaleDB как hypertable.

    TimescaleDB — надстройка над PostgreSQL для временных рядов: она автоматически
    разбивает таблицу наchunks по времени, чтобы запросы за последние часы
    читали мало данных.
    """

    __tablename__ = "metrics"

    # Первичный ключ объявлен в __table_args__ как пара (id, timestamp):
    # для hypertable составной ключ обязателен и должен включать колонку
    # партиционирования. Поле id остаётся автоинкрементным (serial).
    id = Column(Integer, autoincrement=True)
    timestamp = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)
    metric_name = Column(String(128), nullable=False, index=True)
    value = Column(Float, nullable=False)
    host = Column(String(255), default="localhost")
    labels = Column(JSONB, default=dict)
    collected_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))

    # primaryjoin задан явно, потому что у anomalies.metric_id нет ForeignKey:
    # из-за партиционирования TimescaleDB у metrics составной первичный ключ,
    # и одноколоночный FK на него ссылаться не может.
    anomalies = relationship(
        "Anomaly",
        primaryjoin="Metric.id == foreign(Anomaly.metric_id)",
        back_populates="metric",
        lazy="selectin",
    )

    __table_args__ = (
        # TimescaleDB требует, чтобы колонка партиционирования входила в
        # первичный ключ; в схеме БД объявлено PRIMARY KEY (id, timestamp).
        PrimaryKeyConstraint("id", "timestamp", name="metrics_pkey"),
    )


class SecurityEvent(Base):
    """Событие безопасности, извлечённое разбором строки системного лога."""

    __tablename__ = "security_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)
    source_ip = Column(INET, nullable=True, index=True)
    event_type = Column(String(64), nullable=False, index=True)
    user = Column(String(128), nullable=True)
    raw_log = Column(Text, nullable=False)
    severity = Column(String(16), default="INFO", index=True)
    host = Column(String(255), default="localhost")
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))

    incidents = relationship("Incident", back_populates="raw_event", lazy="selectin")


class Anomaly(Base):
    """Аномалия, обнаруженная в метриках системой.

    Аномалию находит Isolation Forest (см. analyzer/anomaly_detector.py).
    Поле score — оценка «непохожести»: чем выше, тем подозрительнее значение.
    """

    __tablename__ = "anomalies"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)
    # Без ForeignKey: у таблицы metrics составной первичный ключ (id, timestamp)
    # из-за партиционирования TimescaleDB, поэтому одноколоночный FK невозможен.
    metric_id = Column(Integer, nullable=True)
    metric_name = Column(String(128), nullable=True)
    value = Column(Float, nullable=True)
    expected_value = Column(Float, nullable=True)
    score = Column(Float, nullable=False, index=True)
    host = Column(String(255), default="localhost")
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))

    metric = relationship(
        "Metric", back_populates="anomalies", primaryjoin="foreign(Anomaly.metric_id) == Metric.id"
    )
    incidents = relationship("Incident", back_populates="anomaly", lazy="selectin")


class Incident(Base):
    """Инцидент безопасности, проанализированный нейросетью.

    Это итоговая сущность, которую видит пользователь: заголовок, описание,
    уровень критичности, техника из справочника MITRE ATT&CK и рекомендация.
    Инцидент может возникать из события безопасности, из аномалии или из обоих.
    """

    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)
    title = Column(String(512), nullable=False)
    description = Column(Text, nullable=True)
    incident_type = Column(String(128), nullable=True)
    severity = Column(String(16), default="LOW", nullable=False, index=True)
    mitre_technique_id = Column(String(32), nullable=True)
    recommended_action = Column(Text, nullable=True)
    explanation = Column(Text, nullable=True)
    status = Column(String(16), default="OPEN", nullable=False, index=True)
    raw_event_ids = Column(ARRAY(Integer), default=list)
    # deprecated: первый элемент raw_event_ids, оставлен для обратной совместимости API
    raw_event_id = Column(Integer, ForeignKey("security_events.id"), nullable=True)
    anomaly_id = Column(Integer, ForeignKey("anomalies.id"), nullable=True)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
    acknowledged_by = Column(String(128), nullable=True)
    # llm_fallback = True означает, что нейросеть была недоступна и инцидент
    # собран шаблонным правилом (см. FALLBACK_INCIDENT в analyzer/llm_agent.py).
    llm_fallback = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))

    raw_event = relationship("SecurityEvent", back_populates="incidents", lazy="selectin")
    anomaly = relationship("Anomaly", back_populates="incidents", lazy="selectin")
    comments = relationship(
        "IncidentComment",
        back_populates="incident",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    @property
    def first_event_id(self) -> int | None:
        """Первый ID события (для обратной совместимости)."""
        if self.raw_event_ids:
            return self.raw_event_ids[0]
        return self.raw_event_id

    @property
    def host(self) -> str | None:
        """Хост инцидента, выведенный из связанного события или аномалии."""
        if self.raw_event is not None:
            return self.raw_event.host
        if self.anomaly is not None:
            return self.anomaly.host
        return None


class IncidentComment(Base):
    """Комментарий к инциденту (Phase 4.5)."""

    __tablename__ = "incident_comments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False)
    author = Column(String(128), nullable=False, default="web-ui")
    text = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC), nullable=False)

    incident = relationship("Incident", back_populates="comments")


class MitreTechnique(Base):
    """Справочник техник атак MITRE ATT&CK.

    Открывается только для чтения: наполняется скриптом deploy/init-db.sql.
    Используется и для классификации инцидентов, и как база для RAG-поиска.
    """

    __tablename__ = "mitre_techniques"

    technique_id = Column(String(32), primary_key=True)
    technique_name = Column(String(255), nullable=False)
    tactic = Column(String(128), nullable=True)
    description = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


# ─── Индексы ───
# Ускоряют типовые запросы: выборку метрик по имени за период, поиск событий
# по типу/IP/критичности, сортировку инцидентов по времени и статусу.
Index("idx_metrics_name_time", Metric.metric_name, Metric.timestamp)
Index("idx_metrics_host", Metric.host, Metric.timestamp)
Index("idx_security_events_type", SecurityEvent.event_type)
Index("idx_security_events_ip", SecurityEvent.source_ip)
Index("idx_security_events_severity", SecurityEvent.severity)
Index("idx_anomalies_score", Anomaly.score)
Index("idx_anomalies_time", Anomaly.timestamp)
Index("idx_incidents_severity", Incident.severity)
Index("idx_incidents_status", Incident.status)
Index("idx_incidents_time", Incident.timestamp)
