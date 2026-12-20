"""Агент разбора инцидентов: GigaChat для анализа и ChromaDB для поиска контекста.

Что происходит при разборе одного события (по шагам):

1. Текст события превращается в **эмбеддинг** — список чисел, описывающий смысл
   фразы. Близкие по смыслу тексты имеют близкие эмбеддинги.
2. По эмбеддингу события в ChromaDB ищутся ближайшие описания техник
   MITRE ATT&CK. Это и есть **RAG** (Retrieval-Augmented Generation,
    «генерация с дополнением поиском»): вместо того чтобы надеяться, что модель
    помнит таксономию атак, ей подкладывают релевантные выдержки в промпт.
3. Событие вместе с найденным контекстом отправляется в GigaChat с просьбой
    вернуть строго определённый JSON.
4. Ответ проверяется схемой Pydantic. Если модель вернула мусор — срабатывает
    запасное правило FALLBACK_INCIDENT.
5. На основе разбора создаётся запись инцидента; при высокой критичности
    отправляется уведомление в Telegram.

Почему RAG, а не «модель сама разберётся»: без подложки контекста модель
называет техники атак по памяти и часто ошибается в номерах. Поиск по своей
базе даёт проверяемый результат — видно, какие именно выдержки попали в промпт.

Техники MITRE ATT&CK в списке ниже намеренно оставлены на английском: это
цитаты из официальной таксономии, они идут в эмбеддинги, а качество векторного
поиска на русском было бы ниже.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import func, select, text, union
from sqlalchemy.ext.asyncio import AsyncSession

from infra_sentinel.analyzer.embedder import create_embedder
from infra_sentinel.api.schemas import IncidentResponse, LLMAnalysisResult
from infra_sentinel.collector import metrics_export as exp
from infra_sentinel.common.redis_bus import EVENTS_CHANNEL, INCIDENTS_CHANNEL, publish_json
from infra_sentinel.core.config import Settings
from infra_sentinel.core.database import get_session_factory
from infra_sentinel.core.models import Anomaly, Incident, SecurityEvent

logger = logging.getLogger("infra-sentinel.analyzer.llm")

# Отдельный логгер для потока аудита инцидентов. Записи выводятся как JSON
# в отдельный логгер, чтобы Promtail мог их забрать, а Grafana — показать
# таблицу инцидентов без подключения к базе данных.
incident_logger = logging.getLogger("infra-sentinel.incidents")

# Модель GigaChat для разбора событий. GigaChat-2 — Lite-тариф: для
# классификации событий и выбора техники MITRE её качества достаточно,
# а расход квоты существенно ниже, чем у Pro/Max.
GIGACHAT_MODEL = "GigaChat-2"

# Системная инструкция для разбора события. На английском намеренно: модель
# лучше следует формату ответа на языке, на котором обучалась активнее.
# Держим её короткой — она уходит в каждый запрос и составляет основную
# статью расхода токенов GigaChat.
SYSTEM_PROMPT = """You are a SOC analyst. Classify the security event, rate its severity and identify the MITRE ATT&CK technique.

Return ONLY a valid JSON object (no markdown, no extra text):
{
  "incident_type": "slug, e.g. brute_force, unauthorized_access, privilege_escalation",
  "severity": "LOW|MEDIUM|HIGH|CRITICAL",
  "mitre_technique_id": "valid MITRE ID (e.g. T1110) or 'unknown'",
  "title": "краткий заголовок инцидента на русском",
  "recommended_action": "конкретное действие на русском, до 50 слов",
  "explanation": "обоснование на русском, до 150 слов"
}

Rules:
- explanation <= 150 words; recommended_action <= 50 words.
- Respond in Russian. Keep technical identifiers in English exactly as given: mitre_technique_id, severity values, incident_type slugs, metric names, host names, IP addresses."""

# Типы событий, которые при уровне INFO не несут признаков инцидента.
# Для них LLM-разбор не запускается: инцидент создаётся сразу, с пометкой
# llm_fallback=True. Это экономит запросы к GigaChat (и эмбеддингам RAG).
TRIVIAL_EVENTS = {"session_opened", "sudo_command", "ssh_accepted_login"}

# Запасной разбор на случай недоступности нейросети. Применяется, когда
# GigaChat не отвечает или вернул ответ, не проходящий проверку схемы.
# Значение llm_fallback в инциденте выставляется именно по incident_type
# == "unclassified" — см. _create_incident().
FALLBACK_INCIDENT = {
    "incident_type": "unclassified",
    "severity": "MEDIUM",
    "mitre_technique_id": "unknown",
    "title": "Требуется ручной разбор инцидента",
    "recommended_action": "Проверьте событие вручную. Изучите логи и проверьте связанную активность.",
    "explanation": "Сервис LLM недоступен. Событие сохранено для ручного разбора.",
}

# Детерминированные правила для известных паттернов атак.
# LLM вызывается только если событие НЕ попало в этот словарь.
# Формат: event_type -> {technique, severity, title, description, action, explanation}
# Подстановка {count} и {ip} происходит при формировании инцидента.
KNOWN_PATTERNS: dict[str, dict[str, str]] = {
    "ssh_failed_login": {
        "technique": "T1110",
        "severity": "LOW",
        "title": "Неудачные попытки входа через SSH",
        "description": (
            "Обнаружено {count} неудачных попыток входа через SSH с IP {ip}. "
            "Типичный брутфорс — автоматический перебор учётных данных."
        ),
        "action": (
            "Проверьте, блокирует ли fail2ban данный IP. При массовых атаках "
            "добавьте подсеть в blacklist или включите rate-limit на sshd."
        ),
        "explanation": (
            "T1110 (Brute Force) — атака перебором паролей. Повторяющиеся "
            "Failed password с одного IP почти всегда означают скрипт, а не "
            "человека. Угроза низкая, пока не достигнут успешный вход."
        ),
    },
    "ssh_invalid_user": {
        "technique": "T1110.001",
        "severity": "MEDIUM",
        "title": "Попытки входа с несуществующими пользователями",
        "description": (
            "Обнаружено {count} попыток SSH-входа с невалидными именами "
            "пользователей с IP {ip}. Признак разведки учётных записей."
        ),
        "action": (
            "Проверьте, не используются ли в системе слабые/дефолтные имена. "
            "Запретите вход для root, ограничьте AllowUsers."
        ),
        "explanation": (
            "T1110.001 (Password Guessing) — перебор не только паролей, но и "
            "имён пользователей. Часто предшествует успешному брутфорсу."
        ),
    },
    "ssh_accepted_login": {
        "technique": "T1078",
        "severity": "LOW",
        "title": "Успешный вход через SSH",
        "description": ("Зафиксирован успешный SSH-вход с IP {ip}. Событие записано для аудита."),
        "action": (
            "Если вход ожидаемый — подтвердите инцидент. Если IP неизвестен — "
            "немедленно проверьте, не скомпрометирован ли аккаунт."
        ),
        "explanation": (
            "T1078 (Valid Accounts) — использование легитимных учётных данных. "
            "Может быть как нормальным входом, так и следствием компрометации."
        ),
    },
    "sudo_command": {
        "technique": "T1548.003",
        "severity": "LOW",
        "title": "Вызов sudo",
        "description": ("Пользователь выполнил команду через sudo с IP {ip} ({count} записей)."),
        "action": (
            "Проверьте контекст: административная работа или необычная "
            "команда? При подозрении — поднимите severity до MEDIUM."
        ),
        "explanation": (
            "T1548.003 (sudo) — легитимный механизм повышения привилегий. "
            "Сам по себе не атака, но важен для аудита."
        ),
    },
    "session_opened": {
        "technique": "T1021.004",
        "severity": "LOW",
        "title": "Открытие SSH-сессии",
        "description": ("Открыта SSH-сессия с IP {ip} ({count} записей)."),
        "action": "Событие информационное, действий не требуется.",
        "explanation": (
            "T1021.004 (SSH) — легитимный удалённый доступ. Фиксируется для "
            "построения цепочки событий."
        ),
    },
}

# Техники MITRE ATT&CK для наполнения векторной базы.
#
# Что такое MITRE ATT&CK: это публичный справочник приёмов, которые применяют
# злоумышленники. Каждая техника имеет идентификатор вида T1110 и относится
# к тактике — цели, которой атакующий достигает (первичный доступ,
# повышение привилегий, сокрытие следов и так далее).
#
# Описания на английском намеренно: они превращаются в эмбеддинги, и перевод
# сузил бы зону поиска по русскоязычным запросам без выигрыша в качестве.
MITRE_TECHNIQUES = [
    {
        "technique_id": "T1110",
        "technique_name": "Brute Force",
        "tactic": "Credential Access",
        "description": "Adversaries may use brute force techniques to gain access to accounts when passwords are unknown or when password hashes are obtained. Without knowledge of the password for an account or hash, adversaries must employ brute force techniques such as guessing or generating likely combinations to gain access to accounts.",
    },
    {
        "technique_id": "T1078",
        "technique_name": "Valid Accounts",
        "tactic": "Initial Access",
        "description": "Adversaries may obtain and abuse credentials of existing accounts as a means of gaining Initial Access, Persistence, Privilege Escalation, or Defense Evasion.",
    },
    {
        "technique_id": "T1021",
        "technique_name": "Remote Services",
        "tactic": "Lateral Movement",
        "description": "Adversaries may use Valid Accounts to interact with remote services, such as SSH, SMB, WinRM, and other remote services.",
    },
    {
        "technique_id": "T1548",
        "technique_name": "Abuse Elevation Control Mechanism",
        "tactic": "Privilege Escalation",
        "description": "Adversaries may abuse existing elevation control mechanisms to circumvent some restrictions placed on them by the operating system or application.",
    },
    {
        "technique_id": "T1070",
        "technique_name": "Indicator Removal",
        "tactic": "Defense Evasion",
        "description": "Adversaries may delete or modify logs to prevent detection of their malicious activities.",
    },
    {
        "technique_id": "T1003",
        "technique_name": "OS Credential Dumping",
        "tactic": "Credential Access",
        "description": "Adversaries may attempt to dump credentials from memory or storage to obtain sensitive account information.",
    },
    {
        "technique_id": "T1053",
        "technique_name": "Scheduled Task/Job",
        "tactic": "Persistence",
        "description": "Adversaries may schedule tasks to run on a recurring basis to maintain Persistence.",
    },
    {
        "technique_id": "T1036",
        "technique_name": "Masquerading",
        "tactic": "Defense Evasion",
        "description": "Adversaries may attempt to disguise names or locations to evade defences.",
    },
    {
        "technique_id": "T1562",
        "technique_name": "Impair Defenses",
        "tactic": "Defense Evasion",
        "description": "Adversaries may disable security tools in order to avoid detection of their malware or tools.",
    },
    {
        "technique_id": "T1499",
        "technique_name": "Endpoint Denial of Service",
        "tactic": "Impact",
        "description": "Adversaries may overload or otherwise slow down defenses on systems, resulting in a Denial of Service condition.",
    },
]


class LLMIncidentAgent:
    """Разбирает события безопасности и аномалии через GigaChat с поиском в RAG."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._running = False
        self._session_factory = get_session_factory()
        # Клиент ChromaDB создаётся лениво — при первом обращении. Импорт
        # библиотеки тоже отложен: она тяжёлая, а без ключа GigaChat RAG
        # всё равно не заработает.
        self._chroma_client = None
        self._rag_initialized = False
        self._wakeup = asyncio.Event()
        # Embedder создаётся по настройкам (GigaChat или локальная модель).
        # Тяжёлая локальная модель при этом не загружается — только при первом embed().
        self._embedder = create_embedder(settings)

    # ─── RAG / ChromaDB ───

    async def _get_chroma_client(self):
        """Получить или создать HTTP-клиент ChromaDB."""
        if self._chroma_client is None:
            import chromadb

            self._chroma_client = chromadb.HttpClient(
                host=self.settings.chroma.host,
                port=self.settings.chroma.port,
            )
        return self._chroma_client

    async def _get_gigachat_embeddings(self, texts: list[str]) -> list[list[float]]:
        """Получить эмбеддинги через настроенный провайдер (GigaChat или локальный).

        Эмбеддинг — это список чисел (вектор), по которому вычисляется
        близость смыслов. Размерность 1024 задаётся выбранной моделью.

        При любой ошибке возвращаются нулевые векторы: RAG не найдёт ничего
        релевантного, но разбор инцидента всё равно произойдёт по запасному
        правилу. Прерывать весь поток анализа из-за недоступности эмбеддингов
        неправильно.
        """
        try:
            return await self._embedder.embed(texts)
        except Exception:
            logger.exception("Embeddings failed, using zero vectors")
            return [[0.0] * self._embedder.dimension for _ in texts]

    async def initialize_rag(self) -> None:
        """Наполнить ChromaDB техниками MITRE ATT&CK.

        Метод идемпотентный: повторный вызов ничего не добавляет, если база
        уже заполнена. Это важно, потому что вызывается он из поиска перед
        каждым разбором — проверять «пусто ли» вручную было бы ошибкоопасно.
        """
        if self._rag_initialized:
            return

        try:
            client = await self._get_chroma_client()
            # get_or_create_collection вместо create: второй метод упал бы
            # при повторном вызове с «collection already exists».
            collection = client.get_or_create_collection("mitre_techniques")

            # Если записи уже есть — наполнение не требуется.
            existing = collection.count()
            if existing > 0:
                logger.info("ChromaDB already seeded with %d techniques", existing)
                self._rag_initialized = True
                return

            # ChromaDB принимает данные тремя параллельными списками:
            # идентификаторы, тексты и метаданные. Порядок элементов общий.
            ids = [t["technique_id"] for t in MITRE_TECHNIQUES]
            documents = [t["description"] for t in MITRE_TECHNIQUES]
            metadatas = [
                {
                    "name": t["technique_name"],
                    "tactic": t["tactic"],
                    "technique_id": t["technique_id"],
                }
                for t in MITRE_TECHNIQUES
            ]

            # Векторы считаем через GigaChat, а не через локальную модель:
            # иначе пришлось бы держать ещё одну модель в контейнере.
            embeddings = await self._get_gigachat_embeddings(documents)

            collection.add(
                ids=ids,
                documents=documents,
                metadatas=metadatas,
                embeddings=embeddings,
            )

            self._rag_initialized = True
            logger.info(
                "RAG initialized: %d MITRE techniques seeded into ChromaDB",
                len(MITRE_TECHNIQUES),
            )

        except Exception:
            # Сбой RAG не блокирует работу: поиск просто вернёт пустой список,
            # и модель разберёт событие без справочного контекста.
            logger.exception("RAG initialization failed")

    async def _search_mitre_rag(
        self, session: AsyncSession, query_text: str, top_k: int = 2
    ) -> list[dict]:
        """Найти в ChromaDB техники MITRE ATT&CK, близкие по смыслу к запросу.

        top_k — сколько ближайших совпадений вернуть. Два — компромисс между
        качеством и расходом токенов: лишние выдержки размывают ответ модели
        и раздувают промпт.
        """
        try:
            # Убеждаемся, что база наполнена: поиск по пустой коллекции
            # вернул бы пустоту при первом запуске.
            await self.initialize_rag()

            client = await self._get_chroma_client()
            collection = client.get_or_create_collection("mitre_techniques")

            # Запрос тоже превращается в эмбеддинг — сравнивать нужно вектор
            # с вектором, а не текст с текстом.
            query_embeddings = await self._get_gigachat_embeddings([query_text])

            results = collection.query(
                query_embeddings=query_embeddings,
                n_results=top_k,
            )

            # ChromaDB возвращает результаты группами по запросу: поэтому
            # каждый список берётся с индексом [0].
            techniques = []
            ids = results.get("ids", [[]])[0]
            documents = results.get("documents", [[]])[0]
            metadatas = results.get("metadatas", [[]])[0]
            distances = results.get("distances", [[]])[0]

            for i, technique_id in enumerate(ids):
                techniques.append(
                    {
                        "id": technique_id,
                        "name": metadatas[i].get("name", "") if i < len(metadatas) else "",
                        "tactic": metadatas[i].get("tactic", "") if i < len(metadatas) else "",
                        "description": documents[i] if i < len(documents) else "",
                        # distance — расстояние между векторами: чем меньше,
                        # тем ближе совпадение по смыслу.
                        "distance": distances[i] if i < len(distances) else 0.0,
                    }
                )
            return techniques

        except Exception:
            logger.exception("RAG search failed, using fallback")
            return []

    # ─── Разбор нейросетью ───

    async def _analyze_with_llm(self, event_text: str, mitre_context: list[dict]) -> dict:
        """Отправить событие в GigaChat и проверить ответ по схеме Pydantic.

        Промпт на английском намеренно: модель лучше следует формату ответа
        на языке, на котором обучалась активнее, а поля JSON-структуры и так
        заданы английскими именами. Перевод соответствовал бы внешнему виду
        кода, но снижал бы качество классификации.
        """
        try:
            from gigachat import GigaChat

            chat = GigaChat(
                credentials=self.settings.gigachat.auth_key,
                scope=self.settings.gigachat.scope,
                verify_ssl_certs=self.settings.gigachat.verify_ssl,
                # Явно фиксируем Lite-модель: без этого используется дефолт SDK,
                # который может отличаться между версиями библиотеки и тарифами.
                model=GIGACHAT_MODEL,
            )

            # Контекст из RAG укладывается в текст по одной строке на технику.
            # Описание обрезается до 200 символов: полные описания ATT&CK
            # длинные, а раздувать промпт незачем — модели нужен смысл,
            # а не весь текст статьи.
            context_lines = [
                f"- {t['id']} ({t.get('tactic', 'unknown')}): {t['name']} — {t['description'][:200]}..."
                for t in mitre_context
            ]
            # Если суммарный контекст всё же разросся (необычно длинные
            # описания), оставляем только первую — самую близкую — технику.
            # Это страховка от раздувания промпта.
            if sum(len(line) for line in context_lines) > 1500:
                context_lines = context_lines[:1]
            mitre_context_text = "\n".join(context_lines) or "No relevant MITRE techniques found."

            # Инструкция (SYSTEM_PROMPT) вынесена в константу, чтобы её длину
            # можно было измерить и держать под контролем. В запрос добавляются
            # только текст события и найденный RAG-контекст.
            prompt = (
                f"{SYSTEM_PROMPT}\n\n"
                f"Event: {event_text}\n\n"
                f"Relevant MITRE ATT&CK techniques:\n{mitre_context_text}"
            )

            response = chat.chat(
                {"messages": [{"role": "user", "content": prompt}]},
            )

            # Разбор ответа: библиотека может вернуть объект с полем choices
            # (формат, совместимый с OpenAI) или обычный словарь.
            content = ""
            if hasattr(response, "choices") and response.choices:
                content = response.choices[0].message.content or ""
            elif isinstance(response, dict) and response.get("choices"):
                content = response["choices"][0]["message"]["content"] or ""

            # Модель иногда всё же оборачивает JSON в блоки кода, несмотря
            # на запрет в промпте. Такие обёртки снимаются до разбора.
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0].strip()
            elif "```" in content:
                content = content.split("```")[1].split("```")[0].strip()

            content = content.strip()

            # Проверка схемы. Если модель вернула не тот уровень критичности
            # или пропустила поле, здесь возникнет исключение валидации —
            # и разбор уйдёт на запасное правило.
            analysis = LLMAnalysisResult.model_validate_json(content)

            logger.info(
                "LLM analysis successful: %s (%s), MITRE=%s",
                analysis.incident_type,
                analysis.severity,
                analysis.mitre_technique_id,
            )
            return analysis.model_dump()

        except Exception:
            # Любая ошибка — сети, ключа, формата ответа — приводит к запасному
            # разбору. Инцидент при этом не теряется: он сохраняется, но с
            # признаком llm_fallback=True.
            logger.exception("LLM analysis failed, using fallback")
            return dict(FALLBACK_INCIDENT)

    # ─── Создание инцидента ───

    async def _create_incident(
        self,
        session: AsyncSession,
        analysis: dict,
        source_event=None,
        source_anomaly=None,
        llm_fallback: bool | None = None,
        description: str | None = None,
        raw_event_ids: list[int] | None = None,
    ) -> Incident:
        """Сохранить результат разбора как запись инцидента.

        Источник передаётся только один: либо событие из лога, либо аномалия
        в метриках. В заголовок выносится уровень критичности и тип — этого
        достаточно, чтобы отличить инциденты в списке.
        """
        title = analysis.get("title") or (
            f"[{analysis.get('severity', 'MEDIUM')}] {analysis.get('incident_type', 'unknown')}"
        )
        if raw_event_ids is not None:
            event_ids = list(raw_event_ids)
        elif source_event is not None:
            event_ids = [source_event.id]
        else:
            event_ids = []
        incident = Incident(
            title=title,
            # description можно передать явно (агрегированные события):
            # по умолчанию берётся объяснение модели.
            description=description or analysis.get("explanation", ""),
            incident_type=analysis.get("incident_type"),
            severity=analysis.get("severity", "MEDIUM"),
            mitre_technique_id=analysis.get("mitre_technique_id"),
            recommended_action=analysis.get("recommended_action"),
            explanation=analysis.get("explanation"),
            status="OPEN",
            raw_event_ids=event_ids,
            raw_event_id=event_ids[0] if event_ids else None,
            anomaly_id=source_anomaly.id if source_anomaly else None,
            # Признак запасного разбора по умолчанию выставляется по значению
            # incident_type: "unclassified" встречается только в
            # FALLBACK_INCIDENT. Явное значение передаётся, когда инцидент
            # создан без LLM намеренно (например, для тривиального события).
            llm_fallback=(
                llm_fallback
                if llm_fallback is not None
                else (
                    analysis.get("incident_type") == "unclassified"
                    if isinstance(analysis, dict)
                    else False
                )
            ),
        )
        session.add(incident)
        await session.commit()
        await session.refresh(incident)
        exp.INCIDENTS_TOTAL.labels(severity=incident.severity).inc()
        logger.info(
            "Incident created: id=%d, type=%s, severity=%s",
            incident.id,
            incident.incident_type,
            incident.severity,
        )
        self._emit_incident_log(incident)
        try:
            payload = IncidentResponse.model_validate(incident).model_dump(mode="json")
            await publish_json(self.settings, INCIDENTS_CHANNEL, payload)
        except Exception:
            logger.exception("Failed to publish incident to Redis Pub/Sub")
        return incident

    async def _create_fallback_incident(
        self,
        session: AsyncSession,
        event: SecurityEvent,
        *,
        incident_type: str,
        severity: str,
        explanation: str,
    ) -> Incident:
        """Создать инцидент без обращения к нейросети.

        Используется для тривиальных событий, где LLM-разбор не нужен.
        Инцидент всё равно сохраняется в БД и помечается llm_fallback=True,
        чтобы отличить его от инцидентов, разобранных моделью.
        """
        analysis = {
            "incident_type": incident_type,
            "severity": severity,
            "mitre_technique_id": "unknown",
            "title": f"[{severity}] {incident_type}",
            "recommended_action": "Действий не требуется.",
            "explanation": explanation,
        }
        return await self._create_incident(
            session,
            analysis,
            source_event=event,
            llm_fallback=True,
        )

    def _try_pattern_match(
        self,
        event_type: str,
        count: int,
        source_ip: str | None,
    ) -> dict | None:
        """Попытаться сопоставить событие с известным паттерном.

        Возвращает готовый dict для создания инцидента или None, если
        паттерн неизвестен (тогда нужен LLM).
        """
        if not self.settings.llm_pattern_matching_enabled:
            return None
        pattern = KNOWN_PATTERNS.get(event_type)
        if not pattern:
            return None
        ip_label = source_ip or "неизвестного IP"
        return {
            "incident_type": event_type,
            "severity": pattern["severity"],
            "mitre_technique_id": pattern["technique"],
            "title": pattern["title"],
            "description": pattern["description"].format(count=count, ip=ip_label),
            "recommended_action": pattern["action"],
            "explanation": pattern["explanation"],
            "llm_fallback": False,  # это не fallback, это правило
            "matched_by": "pattern",
        }

    async def _create_incident_from_pattern(
        self,
        session: AsyncSession,
        pattern: dict,
        event_ids: list[int],
        source_ips: list[str],
        count: int,
        first_timestamp: datetime,
    ) -> None:
        """Создать инцидент с массивом событий из детерминированного правила."""
        now = datetime.now(UTC)
        ip_label = self._format_ips(source_ips)

        description = pattern["description"]
        if "{count}" in description or "{ip}" in description:
            description = description.format(count=count, ip=ip_label)

        mitre_technique_id = pattern.get("mitre_technique_id") or pattern.get("technique")
        recommended_action = pattern.get("recommended_action") or pattern.get("action")

        incident = Incident(
            timestamp=first_timestamp or now,
            title=pattern["title"],
            description=description,
            incident_type=pattern["incident_type"],
            severity=pattern["severity"],
            mitre_technique_id=mitre_technique_id,
            recommended_action=recommended_action,
            explanation=pattern["explanation"],
            status="OPEN",
            raw_event_ids=event_ids,
            raw_event_id=event_ids[0] if event_ids else None,  # deprecated alias
            llm_fallback=False,
            created_at=now,
        )
        session.add(incident)
        await session.commit()
        await session.refresh(incident)

        logger.info(
            "Created pattern incident #%d: %s (count=%d, ips=%s, events=%d)",
            incident.id,
            pattern["incident_type"],
            count,
            ip_label,
            len(event_ids),
        )
        exp.INCIDENTS_PATTERN_MATCHED.labels(event_type=pattern["incident_type"]).inc()

    def _format_ips(self, ips: list[str]) -> str:
        """Форматировать список IP для описания."""
        if not ips:
            return "неизвестных IP"
        if len(ips) == 1:
            return ips[0]
        if len(ips) <= 3:
            return ", ".join(ips)
        return f"{', '.join(ips[:3])} и ещё {len(ips) - 3}"

    @staticmethod
    def _emit_incident_log(incident: Incident) -> None:
        """Вывести инцидент одной JSON-строкой для дашборда на Loki.

        Grafana не умеет читать TimescaleDB напрямую, поэтому поток аудита
        заодно служит источником для таблицы инцидентов на дашборде.
        Отдельный логгер выбран, чтобы строки оставались разборными отдельно
        от человекочитаемых логов приложения.

        Формат строки: префикс лога + JSON. Promtail сначала вырезает JSON
        регулярным выражением, потом разбирает его — см.
        deploy/promtail/promtail-config.yaml.
        """
        incident_logger.info(
            json.dumps(
                {
                    "id": incident.id,
                    "timestamp": incident.timestamp.isoformat() if incident.timestamp else None,
                    "severity": incident.severity,
                    "incident_type": incident.incident_type,
                    "status": incident.status,
                    "mitre_technique_id": incident.mitre_technique_id,
                    "title": incident.title,
                    "recommended_action": incident.recommended_action,
                    "llm_fallback": incident.llm_fallback,
                },
                # ensure_ascii=False сохраняет кириллицу в тексте читаемой,
                # а не превращает её в \uXXXX-последовательности.
                ensure_ascii=False,
            )
        )

    # ─── Уведомления Telegram ───

    async def _send_telegram_alert(self, incident: Incident) -> None:
        """Отправить уведомление в Telegram для инцидентов уровня HIGH и выше.

        Если Telegram не настроен (нет токена или chat_id), метод молча
        выходит: отсутствие уведомлений не должно мешать созданию инцидента.
        """
        if not self.settings.telegram.is_configured:
            return

        try:
            text = (
                f"🚨 *Infra-Sentinel Alert*\n\n"
                f"ID: #{incident.id}\n"
                f"Severity: *{incident.severity}*\n"
                f"Type: {incident.incident_type or 'unknown'}\n"
                f"MITRE: {incident.mitre_technique_id or 'N/A'}\n\n"
                f"{incident.description or 'Описание отсутствует'}\n\n"
                f"Action: {incident.recommended_action or 'Проверьте вручную'}"
            )

            async with httpx.AsyncClient() as client:
                await client.post(
                    f"{self.settings.telegram.api_url}{self.settings.telegram.bot_token}/sendMessage",
                    json={
                        "chat_id": self.settings.telegram.chat_id,
                        "text": text,
                        # Markdown разрешает выделение звёздочками, которое
                        # используется выше в тексте.
                        "parse_mode": "Markdown",
                    },
                    timeout=10.0,
                )
            logger.info("Telegram alert sent for incident #%d", incident.id)
        except Exception:
            # Ошибка отправки не должна прерывать обработку очереди:
            # остальные инциденты должны получить свои уведомления.
            logger.exception("Failed to send Telegram alert")

    # ─── Обработка ───

    async def process_security_event(self, event: SecurityEvent) -> None:
        """Провести событие безопасности через весь конвейер разбора.

        Запрос к RAG строится из типа события и исходной строки лога — вместе
        они дают достаточно смысла для поиска похожих техник.
        """
        async with self._session_factory() as session:
            # Пробуем правило для одиночных событий тоже.
            source_ip = str(event.source_ip) if getattr(event, "source_ip", None) else None
            pattern_result = self._try_pattern_match(
                event.event_type,
                count=1,
                source_ip=source_ip,
            )
            if pattern_result is not None:
                logger.info(
                    "Pattern matched: %s from %s, count=1 (LLM skipped)",
                    event.event_type,
                    source_ip,
                )
                await self._create_incident_from_pattern(
                    session,
                    pattern_result,
                    [event.id],
                    [source_ip] if source_ip else [],
                    1,
                    getattr(event, "timestamp", None) or datetime.now(UTC),
                )
                return

            # Тривиальные INFO-события не требуют нейросети: инцидент
            # создаётся сразу, без запроса эмбеддингов в RAG и без GigaChat.
            if (
                getattr(event, "severity", None) == "INFO"
                and getattr(event, "event_type", None) in TRIVIAL_EVENTS
            ):
                await self._create_fallback_incident(
                    session,
                    event,
                    incident_type="info_event",
                    severity="LOW",
                    explanation="Тривиальное событие, LLM-анализ не требуется",
                )
                return

            # Ищем релевантные техники MITRE ATT&CK.
            mitre_context = await self._search_mitre_rag(
                session,
                f"{event.event_type} {event.raw_log}",
                top_k=2,
            )

            # Разбираем нейросетью с найденным контекстом.
            logger.info("No pattern for %s, calling LLM", event.event_type)
            exp.INCIDENTS_LLM_CALLED.labels(event_type=event.event_type).inc()
            analysis = await self._analyze_with_llm(event.raw_log, mitre_context)

            # Создаём инцидент со ссылкой на исходное событие.
            incident = await self._create_incident(session, analysis, source_event=event)

            # Уведомление отправляется только при высокой критичности:
            # иначе Telegram заполнился бы рутинными записями.
            if incident.severity in ("HIGH", "CRITICAL"):
                await self._send_telegram_alert(incident)

    # ─── Агрегация событий ───

    async def _compute_adaptive_window(self, session: AsyncSession) -> int:
        """Вычислить оптимальное окно на основе частоты событий.

        Таблица решений:
          ≥ 20 событий/10мин → 5 мин  (быстрая реакция при высокой атаке)
          ≥ 5 событий/10мин  → 15 мин (баланс)
          ≥ 2 событий/10мин  → 30 мин (терпеливая агрегация)
          иначе              → 60 мин (максимальная экономия)
        """
        cutoff = datetime.now(UTC) - timedelta(minutes=10)
        stmt = text("""
            SELECT COUNT(*) FROM security_events
            WHERE timestamp > :cutoff AND severity = 'WARNING'
              AND id NOT IN (
                  SELECT UNNEST(raw_event_ids) FROM incidents
                  WHERE raw_event_ids IS NOT NULL AND raw_event_ids != '{}'
                  UNION
                  SELECT raw_event_id FROM incidents
                  WHERE raw_event_id IS NOT NULL
              )
        """).bindparams(cutoff=cutoff)
        result = await session.execute(stmt)
        recent_count = result.scalar() or 0

        if recent_count >= 20:
            return 5
        elif recent_count >= 5:
            return 15
        elif recent_count >= 2:
            return 30
        else:
            return 60

    async def _get_aggregated_events(
        self, session: AsyncSession, window_minutes: int | None = None
    ) -> list[dict]:
        """Группировать по event_type, собирать массивы IP и event_ids.

        Адаптивная агрегация: окно зависит от частоты событий. Если
        window_minutes не передан — вычисляем динамически.
        """
        if window_minutes is None:
            window_minutes = await self._compute_adaptive_window(session)

        min_count = self.settings.aggregation_min_count
        max_group = self.settings.aggregation_max_group_size
        cutoff = datetime.now(UTC) - timedelta(minutes=window_minutes)

        logger.info(
            "Aggregation query: window=%d min, min_count=%d, max_group=%d, cutoff=%s",
            window_minutes,
            min_count,
            max_group,
            cutoff,
        )

        stmt = text("""
            SELECT se.event_type,
                   ARRAY_AGG(DISTINCT se.source_ip::text)
                       FILTER (WHERE se.source_ip IS NOT NULL) AS source_ips,
                   ARRAY_AGG(se.id ORDER BY se.id) AS event_ids,
                   COUNT(*) AS count,
                   MIN(se.timestamp) AS first_timestamp
            FROM security_events se
            WHERE se.timestamp >= :cutoff
              AND se.severity = 'WARNING'
              AND se.id NOT IN (
                  SELECT UNNEST(raw_event_ids)
                  FROM incidents
                  WHERE raw_event_ids IS NOT NULL AND raw_event_ids != '{}'
                  UNION
                  SELECT raw_event_id
                  FROM incidents
                  WHERE raw_event_id IS NOT NULL
              )
            GROUP BY se.event_type
            HAVING COUNT(*) >= :min_count
            ORDER BY count DESC
            LIMIT :max_group
        """).bindparams(
            cutoff=cutoff,
            min_count=min_count,
            max_group=max_group,
        )

        result = await session.execute(stmt)
        rows = result.fetchall()

        groups = [
            {
                "event_type": row.event_type,
                "source_ips": list(row.source_ips or []),
                "event_ids": list(row.event_ids or []),
                "count": row.count,
                "first_timestamp": row.first_timestamp,
            }
            for row in rows
        ]

        # Метрики эффективности
        if groups:
            total_events = sum(g["count"] for g in groups)
            exp.INCIDENTS_AGGREGATED_EVENTS.labels(
                window=str(window_minutes), min_count=str(min_count)
            ).inc(total_events)
            exp.INCIDENTS_AGGREGATED_GROUPS.inc(len(groups))

        logger.info("Aggregation returned %d groups", len(groups))
        return groups

    async def _get_unprocessed_info_events(self, session: AsyncSession) -> list[SecurityEvent]:
        """Необработанные события, не попавшие в WARNING-агрегацию.

        «Обработанность» определяется так же, как в основном цикле: событие
        считается разобранным, если на него ссылается инцидент.
        """
        cutoff = datetime.now(UTC) - timedelta(hours=1)
        processed_ids = union(
            select(func.unnest(Incident.raw_event_ids).label("event_id")).where(
                Incident.raw_event_ids.is_not(None)
            ),
            select(Incident.raw_event_id.label("event_id")).where(
                Incident.raw_event_id.is_not(None)
            ),
        ).subquery()
        processed_event_ids = select(processed_ids.c.event_id)
        result = await session.execute(
            select(SecurityEvent)
            .where(
                SecurityEvent.timestamp > cutoff,
                SecurityEvent.id.not_in(processed_event_ids),
                SecurityEvent.severity != "WARNING",
            )
            .order_by(SecurityEvent.timestamp)
            .limit(10)
        )
        return list(result.scalars().all())

    async def _process_single_event(self, session: AsyncSession, event_id: int) -> None:
        """Обработать одиночное событие из агрегированной группы."""
        event = await session.get(SecurityEvent, event_id)
        if event:
            await self.process_security_event(event)

    async def process_aggregated_event(
        self,
        session: AsyncSession,
        event_type: str,
        event_ids: list[int],
        source_ips: list[str],
        count: int,
        first_timestamp: datetime,
    ) -> None:
        """Обработать агрегированную группу событий.

        Группа собирается по event_type: все IP и ID событий хранятся
        в инциденте массивами, LLM вызывается один раз на группу (или
        не вызывается, если сработало детерминированное правило).
        """
        logger.info(
            "Processing aggregated event: %s from %s, count=%d",
            event_type,
            self._format_ips(source_ips),
            count,
        )

        if count < self.settings.aggregation_min_count:
            # Одиночное событие — старый путь
            if event_ids:
                await self._process_single_event(session, event_ids[0])
            return

        # Пробуем детерминированное правило
        ip_label = self._format_ips(source_ips)
        pattern_result = self._try_pattern_match(event_type, count, ip_label)
        if pattern_result is not None:
            logger.info(
                "Pattern matched: %s from %s, count=%d (LLM skipped)",
                event_type,
                ip_label,
                count,
            )
            await self._create_incident_from_pattern(
                session,
                pattern_result,
                event_ids,
                source_ips,
                count,
                first_timestamp,
            )
            return

        # LLM-путь: один вызов на всю группу
        await self._analyze_with_llm_and_create_incident(
            session,
            event_type,
            event_ids,
            source_ips,
            count,
            first_timestamp,
        )

    async def _analyze_with_llm_and_create_incident(
        self,
        session: AsyncSession,
        event_type: str,
        event_ids: list[int],
        source_ips: list[str],
        count: int,
        first_timestamp: datetime,
    ) -> None:
        """Разобрать группу событий через LLM и создать один инцидент."""
        if not event_ids:
            return

        # Получаем первое событие для контекста
        event = await session.get(SecurityEvent, event_ids[0])
        if not event:
            return

        first_ip = source_ips[0] if source_ips else None
        # Проверяем, нет ли уже инцидента для этого типа/IP за последний час.
        if first_ip:
            existing = await session.execute(
                select(Incident)
                .where(
                    Incident.description.ilike(
                        f"Обнаружено % попыток {event_type} с IP {first_ip}%"
                    ),
                    Incident.created_at > datetime.now(UTC) - timedelta(hours=1),
                )
                .limit(1)
            )
            if existing.scalar_one_or_none():
                logger.info(
                    "Skipping aggregated event: incident exists for %s/%s",
                    event_type,
                    first_ip,
                )
                return

        ip_label = self._format_ips(source_ips)
        # Формируем описание с правильным склонением
        if count == 1:
            description = f"Обнаружена 1 попытка {event_type} с IP {ip_label}"
        elif 2 <= count <= 4:
            description = f"Обнаружено {count} попытки {event_type} с IP {ip_label}"
        else:
            description = f"Обнаружено {count} попыток {event_type} с IP {ip_label}"

        # Если правила нет — обычный путь через LLM.
        logger.info("No pattern for %s, calling LLM", event_type)
        exp.INCIDENTS_LLM_CALLED.labels(event_type=event_type).inc()

        # Вызываем LLM один раз на всю группу
        rag_context = await self._search_mitre_rag(session, event_type, top_k=2)
        analysis = await self._analyze_with_llm(description, rag_context)

        incident = await self._create_incident(
            session,
            analysis,
            source_event=event,
            description=description,
            raw_event_ids=event_ids,
        )

        logger.info(
            "Created aggregated incident #%d for %d events from %s (%s)",
            incident.id,
            count,
            ip_label,
            event_type,
        )

        if incident.severity in ("HIGH", "CRITICAL"):
            await self._send_telegram_alert(incident)

    async def process_anomaly(self, anomaly: Anomaly) -> None:
        """Провести аномалию в метриках через весь конвейер разбора.

        Запрос к RAG собирается из имени метрики, значения и оценки аномальности.
        """
        async with self._session_factory() as session:
            # Ищем релевантные техники.
            mitre_context = await self._search_mitre_rag(
                session,
                f"anomaly metric={anomaly.metric_name} value={anomaly.value} score={anomaly.score}",
                top_k=2,
            )

            # Если у аномалии нет описания, формируется текстовое по шаблону.
            analysis = await self._analyze_with_llm(
                anomaly.description
                or f"Обнаружена аномалия метрики {anomaly.metric_name}: {anomaly.value}",
                mitre_context,
            )

            # Создаём инцидент со ссылкой на исходную аномалию.
            incident = await self._create_incident(session, analysis, source_anomaly=anomaly)

            # Уведомление только при высокой критичности.
            if incident.severity in ("HIGH", "CRITICAL"):
                await self._send_telegram_alert(incident)

    # ─── Основной цикл ───

    async def _listen_for_events(self) -> None:
        """Будить основной цикл при появлении нового события в Redis Pub/Sub."""
        try:
            import redis.asyncio as aioredis

            client = aioredis.from_url(self.settings.redis.url, decode_responses=True)
            pubsub = client.pubsub()
            await pubsub.subscribe(EVENTS_CHANNEL)
            try:
                async for message in pubsub.listen():
                    if message.get("type") == "message":
                        self._wakeup.set()
            finally:
                with contextlib.suppress(Exception):
                    await pubsub.unsubscribe(EVENTS_CHANNEL)
                with contextlib.suppress(Exception):
                    await pubsub.close()
                await client.aclose()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Event listener failed")

    async def run(self) -> None:
        """Основной цикл агента: обрабатывать новые необработанные записи.

        «Обработанность» определяется косвенно: событие считается разобранным,
        если по нему уже есть инцидент. Отдельного флага не нужно.
        """
        self._running = True
        logger.info("LLMIncidentAgent started")
        listener = asyncio.create_task(self._listen_for_events())

        while self._running:
            try:
                async with self._session_factory() as session:
                    # Берём только записи за последний час. Старее — уже
                    # рассмотрены или устарели для актуального разбора.
                    cutoff = datetime.now(UTC) - timedelta(hours=1)

                    # WARNING-события (SSH brute-force и т.п.) обрабатываются
                    # агрегированно по event_type: все IP и ID событий
                    # собираются в один инцидент — один запрос к GigaChat
                    # (или ни одного при срабатывании правила) вместо N.
                    groups = await self._get_aggregated_events(session)
                    logger.info("Aggregated events count: %d", len(groups))
                    for group in groups:
                        await self.process_aggregated_event(
                            session,
                            event_type=group["event_type"],
                            event_ids=group["event_ids"],
                            source_ips=group["source_ips"],
                            count=group["count"],
                            first_timestamp=group["first_timestamp"],
                        )

                    # Остальные события (INFO и прочие) — по одному, как раньше.
                    # Не более 10 событий за проход: разбор одного события
                    # означает несколько обращений к GigaChat, и без ограничения
                    # один цикл мог бы занять минуты.
                    events = await self._get_unprocessed_info_events(session)
                    for event in events:
                        if (
                            getattr(event, "severity", None) == "INFO"
                            and event.event_type in TRIVIAL_EVENTS
                        ):
                            await self._create_fallback_incident(
                                session,
                                event,
                                incident_type="info_event",
                                severity="LOW",
                                explanation="Тривиальное событие, LLM-анализ не требуется",
                            )
                        else:
                            await self.process_security_event(event)

                    # То же для аномалий, лимит меньше — их меньше по определению.
                    processed_anomaly_ids = (
                        select(Incident.anomaly_id)
                        .where(Incident.anomaly_id.is_not(None))
                        .scalar_subquery()
                    )
                    result = await session.execute(
                        select(Anomaly)
                        .where(
                            Anomaly.timestamp > cutoff,
                            Anomaly.id.not_in(processed_anomaly_ids),
                        )
                        .order_by(Anomaly.timestamp)
                        .limit(5)
                    )
                    anomalies = result.scalars().all()

                    for anomaly in anomalies:
                        await self.process_anomaly(anomaly)

            except Exception:
                logger.exception("Error in LLM agent cycle")

            # Проверка раз в минуту: реже — инциденты копятся, чаще —
            # создавалась бы нагрузка на GigaChat без новых данных.
            # Публикация в Redis (simulate) будит цикл раньше таймаута.
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wakeup.wait(), timeout=60)
            self._wakeup.clear()

        listener.cancel()

    def stop(self) -> None:
        """Остановить агента. Цикл завершится на следующей итерации."""
        self._running = False
        logger.info("LLMIncidentAgent stopping...")
