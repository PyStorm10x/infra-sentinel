import { useState } from 'react'
import { S } from '../i18n/strings'
import { askDocs, type DocsEngine } from '../services/api'
import { Card } from '../components/ui'
import styles from '../styles/app.module.css'

// ─── Данные ───
interface TechItem {
  label: string
  role: string
  usage: string
}

interface Layer {
  name: string
  hint: string
  items: TechItem[]
}

const LAYERS: Layer[] = [
  {
    name: S.layerBackend,
    hint: S.layerBackendHint,
    items: [
      {
        label: 'Python 3.11',
        role: 'Единый язык для Collector, API и Analyzer: асинхронные сервисы на asyncio, общий пакет infra_sentinel и строгая типизация.',
        usage:
          'asyncio.gather(..., return_exceptions=True) изолирует фоновые задачи, asyncio.to_thread выносит блокирующие вызовы (psutil, sentence-transformers) из event loop.',
      },
      {
        label: 'FastAPI',
        role: 'REST API с автовалидацией Pydantic, OpenAPI-документацией и поддержкой SSE. Публичное чтение, мутации под X-API-Key (ADR-012).',
        usage:
          'Роутеры /api/v1/*, lifespan для embedder и фоновых задач, middleware _restore_api_prefix для работы за Traefik со stripPrefix, Swagger на /docs.',
      },
      {
        label: 'SQLAlchemy 2',
        role: 'Асинхронный ORM поверх asyncpg: модели Metric, SecurityEvent, Anomaly, Incident, IncidentComment, MitreTechnique.',
        usage:
          'AsyncSession на запрос, select/insert с явными колонками, связи без FK там, где мешает партиционирование TimescaleDB (ADR-003).',
      },
      {
        label: 'Pydantic v2',
        role: 'Валидация запросов и ответов API, настройки приложения через pydantic-settings и схемы ответов LLM.',
        usage:
          'Плоский Settings с алиасами и валидатором _reject_placeholder_secrets; AskRequest, AskResponse, IncidentResponse и LLMAnalysisResult описывают контракты.',
      },
      {
        label: 'Uvicorn',
        role: 'ASGI-сервер, который запускает FastAPI внутри контейнера api.',
        usage:
          'В production слушает :8000 за Traefik и nginx; в dev запускается с --reload; healthcheck проверяет /health.',
      },
    ],
  },
  {
    name: S.layerData,
    hint: S.layerDataHint,
    items: [
      {
        label: 'PostgreSQL 16',
        role: 'Основное хранилище метрик, событий безопасности, аномалий, инцидентов, комментариев и справочника MITRE ATT&CK.',
        usage:
          'Таблицы создаются из deploy/init-db.sql при первом старте тома; индексы по severity, status, timestamp и GIN по raw_event_ids.',
      },
      {
        label: 'TimescaleDB',
        role: 'Расширение PostgreSQL для временных рядов: гипертаблица metrics с партиционированием по времени.',
        usage:
          'create_hypertable для metrics, time_bucket() в /metrics/aggregate и графиках, retention и непрерывные агрегаты для длинной истории.',
      },
      {
        label: 'Redis 7',
        role: 'Кэш и шина Pub/Sub между сервисами: каналы sentinel.events.new и sentinel.incidents.new.',
        usage:
          'Collector публикует новые события, Analyzer просыпается по ним, API транслирует инциденты в SSE-поток; Redis также хранит эфемерное состояние.',
      },
      {
        label: 'ChromaDB 0.6',
        role: 'Векторное хранилище для RAG: коллекции mitre_techniques, incidents и project_docs.',
        usage:
          'HttpClient к контейнеру chromadb:8000; коллекции хранят эмбеддинги и metadata провайдера, пересоздаются при смене модели (ADR-015).',
      },
    ],
  },
  {
    name: S.layerAi,
    hint: S.layerAiHint,
    items: [
      {
        label: 'GigaChat-2',
        role: 'Облачная LLM: классификация инцидентов со строгим JSON-ответом, выбор техники MITRE и RAG-чат по документации.',
        usage:
          'OAuth-ключ из .env, verify_ssl_certs=False с CA-бандлом; в промпт попадают top-2 техники MITRE; при сбое срабатывает fallback (ADR-008).',
      },
      {
        label: 'sentence-transformers',
        role: 'Локальные эмбеддинги intfloat/multilingual-e5-large (1024 измерения) для офлайн-режима и fallback.',
        usage:
          'LocalEmbedder лениво загружает модель в отдельном потоке, нормализует векторы; FallbackEmbedder переключается на неё при ошибке GigaChat (ADR-014).',
      },
      {
        label: 'Qwen2.5-0.5B',
        role: 'Локальная instruct-LLM для RAG-чата на /about: отвечает на вопросы по документации без внешних API.',
        usage:
          'LocalLLM на transformers (CPU, жадный декодинг, ленивая загрузка, threading.Lock); короткий промпт с нумерованными фрагментами и лимитом 220 токенов.',
      },
      {
        label: 'scikit-learn',
        role: 'Isolation Forest для детекции аномалий в метриках CPU, памяти и сети без размеченных данных.',
        usage:
          'Обучение на 24 часах истории (contamination 0.03, 100 деревьев), проверка последних 5 минут каждые 300 секунд; score = abs(score_samples) (ADR-004).',
      },
      {
        label: 'MITRE ATT&CK',
        role: 'База знаний техник и тактик, по которой классифицируются инциденты и строится RAG-контекст.',
        usage:
          '10 техник в коллекции mitre_techniques; при разборе события top-2 выдержки подкладываются в промпт GigaChat, ответ валидируется по схеме.',
      },
    ],
  },
  {
    name: S.layerObservability,
    hint: S.layerObservabilityHint,
    items: [
      {
        label: 'Prometheus',
        role: 'Pull-сбор числовых метрик приложения и хоста: HTTP-метрики API, метрики Collector, node-exporter.',
        usage:
          'Скрэйпит /metrics API, :9109 Collector и :9100 node-exporter; retention 24 часа; дашборды Grafana строятся на этих рядах.',
      },
      {
        label: 'node-exporter',
        role: 'Экспортёр метрик хоста: CPU, память, диск, сеть, load average.',
        usage:
          'Работает в host-режиме на :9100; Prometheus забирает метрики, Grafana показывает их рядом с метриками приложения.',
      },
      {
        label: 'Grafana',
        role: 'Дашборды мониторинга и исследования логов, доступные по /grafana/ за Traefik.',
        usage:
          'Datasources Prometheus и Loki и дашборды провижинятся из файлов; sub-path настроен через GF_SERVER_ROOT_URL (ADR-013).',
      },
      {
        label: 'Loki',
        role: 'Хранилище логов контейнеров с индексацией по меткам service, severity, incident_type, status.',
        usage:
          'Принимает потоки от Promtail; в Grafana по логам строится таблица инцидентов и audit-поток.',
      },
      {
        label: 'Promtail',
        role: 'Агент доставки логов: читает Docker API и отправляет строки в Loki.',
        usage:
          'Извлекает метки из JSON-строк инцидентов, хранит позиции в томе promtail_positions, не требует доступа к файлам хоста.',
      },
    ],
  },
  {
    name: S.layerFrontend,
    hint: S.layerFrontendHint,
    items: [
      {
        label: 'React 19',
        role: 'SPA-интерфейс SOC-аналитика: Dashboard, Incidents, IncidentDetail, Metrics, Events, Health, About.',
        usage:
          'Функциональные компоненты и хуки, маршрутизация react-router; общий layout с навигацией и индикатором API-ключа.',
      },
      {
        label: 'TypeScript',
        role: 'Типизация API-контрактов, пропсов компонентов и данных графиков.',
        usage:
          'Строгий tsconfig, tsc -b в npm run build; типы ответов API описаны в services/api.ts.',
      },
      {
        label: 'Vite',
        role: 'Dev-сервер с HMR и production-сборка статики фронтенда.',
        usage:
          'В dev проксирует /api на бэкенд; production-бандл копируется в nginx-образ (ADR-011).',
      },
      {
        label: 'TanStack Query',
        role: 'Кэш и синхронизация серверного состояния: запросы, мутации, инвалидация.',
        usage:
          'refetchInterval для живых страниц, staleTime для статики, useMutation для подтверждений и комментариев; SSE обновляет кэш инцидентов.',
      },
      {
        label: 'Recharts',
        role: 'Графики CPU, памяти, событий и severity на Dashboard и Metrics.',
        usage:
          'Линейные и столбчатые графики с кастомными tooltip; данные приходят из /metrics/aggregate и /security/events/stats.',
      },
      {
        label: 'CSS Modules',
        role: 'Изолированные стили компонентов и единая тема через CSS-переменные.',
        usage:
          'app.module.css и tokens.css; адаптивные сетки, тёмная тема, анимации появления карточек.',
      },
    ],
  },
  {
    name: S.layerInfra,
    hint: S.layerInfraHint,
    items: [
      {
        label: 'Docker Compose',
        role: 'Оркестрация 13 сервисов: API, Collector, Analyzer, БД, Redis, ChromaDB, Prometheus, Loki, Promtail, Grafana, pgAdmin, frontend, node-exporter.',
        usage:
          'Единый deploy/docker-compose.yml, healthcheck, restart: unless-stopped, тома для данных и сети sentinel-net + web.',
      },
      {
        label: 'Traefik',
        role: 'Edge-router: единая точка входа на 443, TLS от Let’s Encrypt, маршрутизация по хосту и пути.',
        usage:
          'Лейблы контейнеров: /api со stripPrefix, /docs /metrics /health, /grafana/ без stripPrefix, SPA по Host (ADR-013).',
      },
      {
        label: 'nginx',
        role: 'Отдаёт статику SPA внутри frontend-контейнера и проксирует API-запросы.',
        usage:
          'try_files → index.html для маршрутов SPA, proxy_pass на api:8000 для /api/ и /health; X-API-Key не подставляет.',
      },
      {
        label: 'Let’s Encrypt',
        role: 'Автоматические TLS-сертификаты для домена через Traefik certresolver.',
        usage: 'HTTP-01 challenge, автопродление; сертификаты хранятся в acme.json на хосте.',
      },
      {
        label: 'CA Минцифры',
        role: 'Сертификаты для GigaChat и системные CA для HuggingFace в одном бандле.',
        usage:
          'entrypoint-ca.sh собирает /tmp/ca-bundle.crt из системных CA и /certs/*.crt; REQUESTS_CA_BUNDLE и SSL_CERT_FILE указывают на него (ADR-020).',
      },
    ],
  },
  {
    name: S.layerDelivery,
    hint: S.layerDeliveryHint,
    items: [
      {
        label: 'GitHub Actions',
        role: 'CI/CD-пайплайн: lint → test → docker-build → publish → deploy → notify.',
        usage:
          'Матрица сборки api/collector/analyzer/frontend, публикация в Docker Hub с тегами latest и sha, SSH-деплой в /opt/infra-sentinel, Telegram-уведомления (ADR-021).',
      },
      {
        label: 'Docker Hub',
        role: 'Реестр образов сервисов: pymstorm10x/infra-sentinel-api, -collector, -analyzer, -frontend.',
        usage:
          'CI публикует latest и sha; сервер делает compose pull и up -d --no-build, не собирая образы локально.',
      },
      {
        label: 'pytest',
        role: 'Тесты API, Collector и Analyzer: 137 проверок с моками внешних сервисов.',
        usage:
          'asyncio_mode=auto, фикстуры Settings и фейковых embedder/LLM; запускается в CI до сборки образов.',
      },
      {
        label: 'ruff',
        role: 'Линтер и форматтер Python-кода: ошибки, импорты, баги, безопасность.',
        usage:
          'line-length 100, select E,F,W,I,N,B,A,C4,SIM,UP; шаг lint в CI блокирует сборку при нарушениях.',
      },
      {
        label: 'oxlint',
        role: 'Быстрый линтер фронтенда для TypeScript и React.',
        usage: 'Запускается в frontend-пакете; дополняет tsc -b при сборке.',
      },
    ],
  },
]

interface Feature {
  title: string
  short: string
  detail: string
  how: string
  benefit: string
}

const FEATURES: Feature[] = [
  {
    title: S.featHealthTitle,
    short: S.featHealthShort,
    detail: S.featHealthDetail,
    how: S.featHealthHow,
    benefit: S.featHealthBenefit,
  },
  {
    title: S.featSseTitle,
    short: S.featSseShort,
    detail: S.featSseDetail,
    how: S.featSseHow,
    benefit: S.featSseBenefit,
  },
  {
    title: S.featFpTitle,
    short: S.featFpShort,
    detail: S.featFpDetail,
    how: S.featFpHow,
    benefit: S.featFpBenefit,
  },
  {
    title: S.featBulkTitle,
    short: S.featBulkShort,
    detail: S.featBulkDetail,
    how: S.featBulkHow,
    benefit: S.featBulkBenefit,
  },
  {
    title: S.featCommentsTitle,
    short: S.featCommentsShort,
    detail: S.featCommentsDetail,
    how: S.featCommentsHow,
    benefit: S.featCommentsBenefit,
  },
  {
    title: S.featSimTitle,
    short: S.featSimShort,
    detail: S.featSimDetail,
    how: S.featSimHow,
    benefit: S.featSimBenefit,
  },
  {
    title: S.featCsvTitle,
    short: S.featCsvShort,
    detail: S.featCsvDetail,
    how: S.featCsvHow,
    benefit: S.featCsvBenefit,
  },
  {
    title: S.featSemTitle,
    short: S.featSemShort,
    detail: S.featSemDetail,
    how: S.featSemHow,
    benefit: S.featSemBenefit,
  },
  {
    title: S.featAnomalyTitle,
    short: S.featAnomalyShort,
    detail: S.featAnomalyDetail,
    how: S.featAnomalyHow,
    benefit: S.featAnomalyBenefit,
  },
  {
    title: S.featPatternsTitle,
    short: S.featPatternsShort,
    detail: S.featPatternsDetail,
    how: S.featPatternsHow,
    benefit: S.featPatternsBenefit,
  },
  {
    title: S.featAggregationTitle,
    short: S.featAggregationShort,
    detail: S.featAggregationDetail,
    how: S.featAggregationHow,
    benefit: S.featAggregationBenefit,
  },
  {
    title: S.featRagChatTitle,
    short: S.featRagChatShort,
    detail: S.featRagChatDetail,
    how: S.featRagChatHow,
    benefit: S.featRagChatBenefit,
  },
  {
    title: S.featEmbedderTitle,
    short: S.featEmbedderShort,
    detail: S.featEmbedderDetail,
    how: S.featEmbedderHow,
    benefit: S.featEmbedderBenefit,
  },
  {
    title: S.featObsTitle,
    short: S.featObsShort,
    detail: S.featObsDetail,
    how: S.featObsHow,
    benefit: S.featObsBenefit,
  },
]

interface Adr {
  n: string
  title: string
  short: string
  ctx: string
  sol: string
  gain: string
}

const ADRS: Adr[] = [
  {
    n: '001',
    title: S.adr001Title,
    short: S.adr001Short,
    ctx: S.adr001Ctx,
    sol: S.adr001Sol,
    gain: S.adr001Gain,
  },
  {
    n: '002',
    title: S.adr002Title,
    short: S.adr002Short,
    ctx: S.adr002Ctx,
    sol: S.adr002Sol,
    gain: S.adr002Gain,
  },
  {
    n: '003',
    title: S.adr003Title,
    short: S.adr003Short,
    ctx: S.adr003Ctx,
    sol: S.adr003Sol,
    gain: S.adr003Gain,
  },
  {
    n: '004',
    title: S.adr004Title,
    short: S.adr004Short,
    ctx: S.adr004Ctx,
    sol: S.adr004Sol,
    gain: S.adr004Gain,
  },
  {
    n: '005',
    title: S.adr005Title,
    short: S.adr005Short,
    ctx: S.adr005Ctx,
    sol: S.adr005Sol,
    gain: S.adr005Gain,
  },
  {
    n: '006',
    title: S.adr006Title,
    short: S.adr006Short,
    ctx: S.adr006Ctx,
    sol: S.adr006Sol,
    gain: S.adr006Gain,
  },
  {
    n: '007',
    title: S.adr007Title,
    short: S.adr007Short,
    ctx: S.adr007Ctx,
    sol: S.adr007Sol,
    gain: S.adr007Gain,
  },
  {
    n: '008',
    title: S.adr008Title,
    short: S.adr008Short,
    ctx: S.adr008Ctx,
    sol: S.adr008Sol,
    gain: S.adr008Gain,
  },
  {
    n: '009',
    title: S.adr009Title,
    short: S.adr009Short,
    ctx: S.adr009Ctx,
    sol: S.adr009Sol,
    gain: S.adr009Gain,
  },
  {
    n: '010',
    title: S.adr010Title,
    short: S.adr010Short,
    ctx: S.adr010Ctx,
    sol: S.adr010Sol,
    gain: S.adr010Gain,
  },
  {
    n: '011',
    title: S.adr011Title,
    short: S.adr011Short,
    ctx: S.adr011Ctx,
    sol: S.adr011Sol,
    gain: S.adr011Gain,
  },
  {
    n: '012',
    title: S.adr012Title,
    short: S.adr012Short,
    ctx: S.adr012Ctx,
    sol: S.adr012Sol,
    gain: S.adr012Gain,
  },
  {
    n: '013',
    title: S.adr013Title,
    short: S.adr013Short,
    ctx: S.adr013Ctx,
    sol: S.adr013Sol,
    gain: S.adr013Gain,
  },
  {
    n: '014',
    title: S.adr014Title,
    short: S.adr014Short,
    ctx: S.adr014Ctx,
    sol: S.adr014Sol,
    gain: S.adr014Gain,
  },
  {
    n: '015',
    title: S.adr015Title,
    short: S.adr015Short,
    ctx: S.adr015Ctx,
    sol: S.adr015Sol,
    gain: S.adr015Gain,
  },
  {
    n: '016',
    title: S.adr016Title,
    short: S.adr016Short,
    ctx: S.adr016Ctx,
    sol: S.adr016Sol,
    gain: S.adr016Gain,
  },
  {
    n: '017',
    title: S.adr017Title,
    short: S.adr017Short,
    ctx: S.adr017Ctx,
    sol: S.adr017Sol,
    gain: S.adr017Gain,
  },
  {
    n: '018',
    title: S.adr018Title,
    short: S.adr018Short,
    ctx: S.adr018Ctx,
    sol: S.adr018Sol,
    gain: S.adr018Gain,
  },
  {
    n: '019',
    title: S.adr019Title,
    short: S.adr019Short,
    ctx: S.adr019Ctx,
    sol: S.adr019Sol,
    gain: S.adr019Gain,
  },
  {
    n: '020',
    title: S.adr020Title,
    short: S.adr020Short,
    ctx: S.adr020Ctx,
    sol: S.adr020Sol,
    gain: S.adr020Gain,
  },
  {
    n: '021',
    title: S.adr021Title,
    short: S.adr021Short,
    ctx: S.adr021Ctx,
    sol: S.adr021Sol,
    gain: S.adr021Gain,
  },
]

// ─── Универсальная модалка с секциями (паттерн HealthPage) ───
interface Section {
  label: string
  body: string
}

function InfoModal({
  title,
  subtitle,
  sections,
  onClose,
}: {
  title: string
  subtitle?: string
  sections: Section[]
  onClose: () => void
}) {
  return (
    <div className={styles.modalBackdrop} onClick={onClose}>
      <div
        className={styles.modal}
        onClick={(e) => e.stopPropagation()}
        style={{ maxWidth: 620, maxHeight: '85vh', overflowY: 'auto' }}
        role="dialog"
        aria-modal="true"
        aria-label={title}
      >
        <h2 style={{ marginTop: 0, fontSize: 18 }}>{title}</h2>
        {subtitle && (
          <div className={styles.dim} style={{ marginTop: -6, marginBottom: 12 }}>
            {subtitle}
          </div>
        )}
        {sections.map((s) => (
          <div key={s.label} className={styles.infoSection}>
            <div className={styles.filterLabel}>{s.label}</div>
            <p
              style={{
                margin: '4px 0 0',
                fontSize: 13.5,
                lineHeight: 1.55,
                color: 'var(--color-text)',
              }}
            >
              {s.body}
            </p>
          </div>
        ))}
        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 16 }}>
          <button
            type="button"
            className={`${styles.button} ${styles.buttonPrimary}`}
            onClick={onClose}
          >
            {S.componentClose}
          </button>
        </div>
      </div>
    </div>
  )
}

// ─── Кликабельная карточка (паттерн HealthPage) ───
function InfoCard({
  title,
  short,
  badge,
  index,
  onClick,
}: {
  title: string
  short: string
  badge?: string
  index: number
  onClick: () => void
}) {
  return (
    <div
      className={`${styles.infoCard} ${styles.animateIn}`}
      style={{ animationDelay: `${index * 50}ms`, cursor: 'pointer' }}
      onClick={onClick}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          onClick()
        }
      }}
      aria-label={`${title}: ${short}. Нажмите для подробностей.`}
    >
      <div className={styles.infoCardTop}>
        <strong className={styles.infoCardTitle}>{title}</strong>
        {badge && <span className={styles.adrNum}>{badge}</span>}
      </div>
      <div className={styles.dim} style={{ fontSize: 12, marginTop: 4 }}>
        {short}
      </div>
      <div className={`${styles.dim} ${styles.infoCardMore}`}>Подробности →</div>
    </div>
  )
}

// ─── Модалка технологии (роль → как используется) ───
function TechModal({ item, onClose }: { item: TechItem; onClose: () => void }) {
  return (
    <InfoModal
      title={item.label}
      sections={[
        { label: S.techRoleTitle, body: item.role },
        { label: S.techUsageTitle, body: item.usage },
      ]}
      onClose={onClose}
    />
  )
}

// ─── Чат по документации ───
type ChatMsg = { role: 'user' | 'assistant'; text: string; sources?: string[] }

function AskModal({ engine, onClose }: { engine: DocsEngine; onClose: () => void }) {
  const [input, setInput] = useState('')
  const [messages, setMessages] = useState<ChatMsg[]>([])
  const [pending, setPending] = useState(false)
  const title = engine === 'local' ? S.aboutAskTitleLocal : S.aboutAskTitleGigachat

  const send = async () => {
    const q = input.trim()
    if (!q || pending) return
    setMessages((m) => [...m, { role: 'user', text: q }])
    setInput('')
    setPending(true)
    try {
      const resp = await askDocs(q, engine)
      setMessages((m) => [
        ...m,
        { role: 'assistant', text: resp.answer, sources: resp.sources },
      ])
    } catch {
      setMessages((m) => [...m, { role: 'assistant', text: S.aboutAskError }])
    } finally {
      setPending(false)
    }
  }

  return (
    <div className={styles.modalBackdrop} onClick={onClose}>
      <div
        className={styles.modal}
        onClick={(e) => e.stopPropagation()}
        style={{
          maxWidth: 600,
          display: 'flex',
          flexDirection: 'column',
          maxHeight: '80vh',
        }}
        role="dialog"
        aria-modal="true"
        aria-label={title}
      >
        <h2 style={{ marginTop: 0, fontSize: 18 }}>{title}</h2>
        {engine === 'local' && (
          <div className={styles.dim} style={{ fontSize: 12, marginBottom: 10 }}>
            {S.aboutAskLocalNote}
          </div>
        )}
        <div className={styles.chatLog}>
          {messages.length === 0 && <div className={styles.dim}>{S.aboutAskEmpty}</div>}
          {messages.map((m, i) => (
            <div
              key={i}
              className={m.role === 'user' ? styles.chatMsgUser : styles.chatMsgBot}
            >
              <div>{m.text}</div>
              {m.sources && m.sources.length > 0 && (
                <div className={styles.chatSources}>
                  {S.aboutAskSources}: {m.sources.join(', ')}
                </div>
              )}
            </div>
          ))}
          {pending && (
            <div className={styles.chatMsgBot}>
              <div className={styles.dim}>{S.aboutAskThinking}</div>
            </div>
          )}
        </div>
        <div className={styles.chatInputRow}>
          <input
            className={styles.chatInput}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                void send()
              }
            }}
            placeholder={S.aboutAskPlaceholder}
            maxLength={500}
            aria-label={S.aboutAskPlaceholder}
          />
          <button
            type="button"
            className={`${styles.button} ${styles.buttonPrimary}`}
            onClick={() => void send()}
            disabled={pending || input.trim().length < 3}
          >
            {S.aboutAskSend}
          </button>
        </div>
      </div>
    </div>
  )
}

export function AboutPage() {
  const [activeTech, setActiveTech] = useState<TechItem | null>(null)
  const [activeFeature, setActiveFeature] = useState<Feature | null>(null)
  const [activeAdr, setActiveAdr] = useState<Adr | null>(null)
  const [askEngine, setAskEngine] = useState<DocsEngine | null>(null)

  return (
    <div className={styles.stack}>
      {/* ─── 1. Hero: текст (без метрик, без диаграммы) ─── */}
      <div className={styles.aboutHero}>
        <div>
          <h1 className={styles.pageTitle}>{S.appTitle}</h1>
          <p className={styles.aboutHeroLead}>{S.aboutHeroLead}</p>
          <ul className={styles.aboutHeroPoints}>
            <li>{S.aboutHeroPoint1}</li>
            <li>{S.aboutHeroPoint2}</li>
            <li>{S.aboutHeroPoint3}</li>
            <li>{S.aboutHeroPoint4}</li>
          </ul>
          <div className={styles.aboutHowTo}>{S.aboutHowTo}</div>
        </div>
      </div>

      {/* ─── 2. Технологии (слева) + Возможности (справа) — две колонки ─── */}
      <div className={styles.aboutTwoCol}>
        {/* Левая колонка: кнопка GigaChat + технологии по слоям (бейджи → модалка) */}
        <div className={styles.aboutCol}>
          <button
            type="button"
            className={`${styles.button} ${styles.buttonPrimary} ${styles.aboutAskBtn}`}
            onClick={() => setAskEngine('gigachat')}
            title={S.aboutAskHint}
          >
            {S.aboutAskGigachat}
          </button>
          <Card title={S.aboutTechLayers}>
            <div className={styles.aboutCardBody}>
              <div className={styles.dim} style={{ marginBottom: 12 }}>
                {S.aboutTechHint}
              </div>
              <div className={styles.aboutLayers}>
                {LAYERS.map((layer) => (
                  <div key={layer.name} className={styles.aboutLayer}>
                    <div className={styles.aboutLayerName}>{layer.name}</div>
                    <div className={styles.aboutLayerHint}>{layer.hint}</div>
                    <div className={styles.badgeList}>
                      {layer.items.map((t) => (
                        <button
                          key={t.label}
                          type="button"
                          className={`${styles.techBadge} ${styles.techBadgeBtn}`}
                          onClick={() => setActiveTech(t)}
                          aria-label={`${t.label}: ${S.techRoleTitle}`}
                        >
                          {t.label}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </Card>
        </div>

        {/* Правая колонка: кнопка локальной модели + возможности (карточки → модалка) */}
        <div className={styles.aboutCol}>
          <button
            type="button"
            className={`${styles.button} ${styles.aboutAskBtn}`}
            onClick={() => setAskEngine('local')}
            title={S.aboutAskLocalHint}
          >
            {S.aboutAskLocal}
          </button>
          <Card title={S.aboutFeatures}>
            <div className={styles.aboutCardBody}>
              <div className={styles.dim} style={{ marginBottom: 10 }}>
                {S.aboutFeaturesHint}
              </div>
              <div className={styles.infoGrid}>
                {FEATURES.map((f, i) => (
                  <InfoCard
                    key={f.title}
                    title={f.title}
                    short={f.short}
                    index={i}
                    onClick={() => setActiveFeature(f)}
                  />
                ))}
              </div>
            </div>
          </Card>
        </div>
      </div>

      {/* ─── 3. ADR: карточки → модалка Контекст/Решение/Что даёт ─── */}
      <Card title={S.aboutAdr}>
        <div className={styles.dim} style={{ marginBottom: 10 }}>
          {S.aboutAdrHint}
        </div>
        <div className={`${styles.infoGrid} ${styles.aboutAdrGrid}`}>
          {ADRS.map((a, i) => (
            <InfoCard
              key={a.n}
              title={a.title}
              short={a.short}
              badge={`ADR-${a.n}`}
              index={i}
              onClick={() => setActiveAdr(a)}
            />
          ))}
        </div>
      </Card>

      {/* ─── 4. Ссылки ─── */}
      <Card title={S.aboutLinksTitle}>
        <div className={styles.linkGrid}>
          <a
            className={styles.linkCard}
            href="https://github.com/pystorm10x/infra-sentinel"
            target="_blank"
            rel="noreferrer"
          >
            <span className={styles.linkCardTitle}>{S.aboutRepo}</span>
            <span className={styles.linkCardDesc}>{S.linkRepoDesc}</span>
          </a>
          <a
            className={styles.linkCard}
            href="https://github.com/pystorm10x/infra-sentinel/blob/main/docs/INDEX.md"
            target="_blank"
            rel="noreferrer"
          >
            <span className={styles.linkCardTitle}>{S.aboutDocsProject}</span>
            <span className={styles.linkCardDesc}>{S.linkDocsProjectDesc}</span>
          </a>
          <a className={styles.linkCard} href="/docs" target="_blank" rel="noreferrer">
            <span className={styles.linkCardTitle}>{S.aboutDocs}</span>
            <span className={styles.linkCardDesc}>{S.linkDocsDesc}</span>
          </a>
          <a
            className={styles.linkCard}
            href="/grafana/"
            target="_blank"
            rel="noreferrer"
          >
            <span className={styles.linkCardTitle}>{S.aboutGrafana}</span>
            <span className={styles.linkCardDesc}>{S.linkGrafanaDesc}</span>
          </a>
        </div>
      </Card>

      {/* ─── 5. Футер со сборкой ─── */}
      <div className={styles.aboutFooter}>
        <span>{S.aboutFooterVersion} 0.1.0</span>
        <span>·</span>
        <span>{S.aboutFooterCommit} 8a5edab</span>
        <span>·</span>
        <span>{S.aboutFooterBuild} 2026-12-19</span>
      </div>

      {activeTech && <TechModal item={activeTech} onClose={() => setActiveTech(null)} />}
      {activeFeature && (
        <InfoModal
          title={activeFeature.title}
          subtitle={activeFeature.short}
          sections={[
            { label: S.featDetailTitle, body: activeFeature.detail },
            { label: S.featHowTitle, body: activeFeature.how },
            { label: S.featBenefitTitle, body: activeFeature.benefit },
          ]}
          onClose={() => setActiveFeature(null)}
        />
      )}
      {activeAdr && (
        <InfoModal
          title={`ADR-${activeAdr.n} · ${activeAdr.title}`}
          subtitle={activeAdr.short}
          sections={[
            { label: S.adrCtxTitle, body: activeAdr.ctx },
            { label: S.adrSolTitle, body: activeAdr.sol },
            { label: S.adrGainTitle, body: activeAdr.gain },
          ]}
          onClose={() => setActiveAdr(null)}
        />
      )}
      {askEngine && (
        <AskModal engine={askEngine} onClose={() => setAskEngine(null)} />
      )}
    </div>
  )
}
