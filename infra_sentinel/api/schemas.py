"""Pydantic-схемы: описание формата запросов и ответов API.

Зачем это нужно (если вы работаете с Pydantic впервые):

Pydantic — библиотека проверки данных. Вы описываете форму будущего JSON одним
классом Python, а Pydantic сам проверяет пришедшие данные, сам приведёт типы
(строку "42" в число 42) и сам вернёт понятную ошибку, если данных нет.

Два направления применения здесь:

1. ``*Response`` — форма ответа. FastAPI сериализует объект SQLAlchemy в JSON
   по описанию схемы. Флаг ``from_attributes`` в model_config разрешает читать
   значения не из словаря, а из атрибутов объекта.
2. ``*Filter`` / ``*Create`` — форма входных данных. FastAPI по такой схеме
   разбирает query-параметры или тело запроса.

Правило ``ge=1, le=1000`` в поле limit означает «не меньше 1 и не больше 1000».
Это защита от запроса вида ?limit=1000000, который выгрузил бы всю таблицу.
"""

from __future__ import annotations

from datetime import datetime
from ipaddress import IPv4Address
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

# ─── Метрики ───


class MetricResponse(BaseModel):
    """Один замер метрики в ответе API."""

    id: int
    timestamp: datetime
    metric_name: str
    value: float
    host: str
    labels: dict[str, Any] = {}

    model_config = {"from_attributes": True}


class MetricCreate(BaseModel):
    """Данные для добавления метрики вручную (POST /metrics)."""

    metric_name: str
    value: float
    host: str = "localhost"
    labels: dict[str, Any] = {}


# ─── События безопасности ───


class SecurityEventResponse(BaseModel):
    """Событие безопасности, извлечённое из системного лога."""

    id: int
    timestamp: datetime
    # IPv4Address из asyncpg: Pydantic v2 валидирует его и сериализует
    # в JSON как строку "203.0.113.42". None — для событий без IP.
    source_ip: IPv4Address | None = None
    event_type: str
    user: str | None
    raw_log: str
    severity: str
    host: str

    model_config = {"from_attributes": True}


class SecurityEventFilter(BaseModel):
    """Условия отбора событий. Каждое поле необязательно."""

    event_type: str | None = None
    source_ip: str | None = None
    severity: str | None = None
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


# ─── Аномалии ───


class AnomalyResponse(BaseModel):
    """Аномалия в метриках, обнаруженная Isolation Forest.

    score — оценка аномальности: значение выше порога означает отклонение
    от обычного поведения системы.
    """

    id: int
    timestamp: datetime
    metric_id: int | None
    metric_name: str | None
    value: float | None
    expected_value: float | None
    score: float
    host: str
    description: str | None

    model_config = {"from_attributes": True}


# ─── Инциденты ───


class IncidentResponse(BaseModel):
    """Инцидент безопасности — итоговый результат анализа.

    llm_fallback=True означает, что нейросеть была недоступна и инцидент собран
    запасным правилом, а не разбором модели.
    """

    id: int
    timestamp: datetime
    title: str
    description: str | None
    incident_type: str | None
    severity: str
    mitre_technique_id: str | None
    recommended_action: str | None
    explanation: str | None
    status: str
    acknowledged_at: datetime | None
    acknowledged_by: str | None
    llm_fallback: bool
    raw_event_ids: list[int] = Field(default_factory=list)
    # deprecated: первый элемент raw_event_ids, оставлен для обратной совместимости
    raw_event_id: int | None = None
    anomaly_id: int | None = None
    host: str | None = None

    model_config = {"from_attributes": True}

    @field_validator("raw_event_ids", mode="before")
    @classmethod
    def _coerce_raw_event_ids(cls, value: Any) -> list[int]:
        """None из старых строк трактуем как пустой массив."""
        return list(value) if value else []

    @model_validator(mode="after")
    def _sync_deprecated_raw_event_id(self) -> IncidentResponse:
        """Поддерживаем согласованность массива и deprecated raw_event_id."""
        if not self.raw_event_ids and self.raw_event_id is not None:
            self.raw_event_ids = [self.raw_event_id]
        if self.raw_event_id is None and self.raw_event_ids:
            self.raw_event_id = self.raw_event_ids[0]
        return self


class IncidentDetailResponse(IncidentResponse):
    """Инцидент с полным списком связанных событий безопасности."""

    related_events: list[SecurityEventResponse] = Field(default_factory=list)


class IncidentFilter(BaseModel):
    """Условия отбора инцидентов."""

    severity: str | None = None
    status: str | None = None
    limit: int = Field(default=100, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


class IncidentAcknowledge(BaseModel):
    """Тело запроса на принятие инцидента к сведению (acknowledge)."""

    acknowledged_by: str = "api"


class BulkAcknowledge(BaseModel):
    """Тело запроса массового подтверждения инцидентов."""

    ids: list[int]
    acknowledged_by: str = "web-ui"


class IncidentCommentCreate(BaseModel):
    """Тело запроса на добавление комментария к инциденту."""

    author: str | None = None
    text: str


class IncidentCommentResponse(BaseModel):
    """Комментарий к инциденту в ответе API."""

    id: int
    incident_id: int
    author: str
    text: str
    created_at: datetime

    model_config = {"from_attributes": True}


class SemanticSearchRequest(BaseModel):
    """Запрос семантического поиска по инцидентам."""

    q: str


class SemanticSearchResponse(BaseModel):
    """Ответ семантического поиска: ответ LLM и похожие инциденты."""

    query: str
    answer: str | None
    results: list[IncidentResponse]


# ─── Результат разбора нейросети (внутреннее использование) ───


class LLMAnalysisResult(BaseModel):
    """Структура, которую нейросеть обязана вернуть при разборе инцидента.

    Pydantic проверяет ответ модели: если она вернула не XML или мусор вместо
    JSON, здесь возникнет ошибка валидации, и анализатор уйдёт на запасное
    правило. Поле severity дополнительно ограничено регулярным выражением,
    чтобы не принять выдуманную степень критичности.
    """

    incident_type: str
    severity: str = Field(pattern=r"^(LOW|MEDIUM|HIGH|CRITICAL)$")  # LOW|MEDIUM|HIGH|CRITICAL
    mitre_technique_id: str
    title: str | None = None
    recommended_action: str
    explanation: str
