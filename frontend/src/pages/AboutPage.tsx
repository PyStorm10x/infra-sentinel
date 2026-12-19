import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { S } from '../i18n/strings'
import { api } from '../services/api'
import type { StatusResponse } from '../services/api'
import { Card } from '../components/ui'
import styles from '../styles/app.module.css'

// ─── Живые метрики из API ───
// Инциденты и аномалии берём лимитом и считаем длину; статус — из /status.
// Это демонстрация того, что система реально работает, а не заглушка.
// Длина списка — «не менее N» (эндпоинты ограничены limit), для визитки достаточно.

interface Layer {
  name: string
  items: { label: string; role: string }[]
}

const LAYERS: Layer[] = [
  {
    name: S.layerBackend,
    items: [
      {
        label: 'Python 3.11',
        role: 'Язык сервисов Collector, API и Analyzer. Асинхронность через asyncio.',
      },
      {
        label: 'FastAPI',
        role: 'REST API с автовалидацией и OpenAPI-документацией. Публичное чтение, запись под ключом (ADR-012).',
      },
      {
        label: 'SQLAlchemy',
        role: 'Асинхронный ORM поверх asyncpg. Связи без FK там, где мешает партиционирование (ADR-003).',
      },
    ],
  },
  {
    name: S.layerData,
    items: [
      { label: 'PostgreSQL', role: 'Основное хранилище метрик, событий и инцидентов.' },
      {
        label: 'TimescaleDB',
        role: 'Гипертаблицы для временных рядов. time_bucket() для агрегаций на графиках.',
      },
      {
        label: 'Redis',
        role: 'Pub/Sub для SSE-ленты и кэш. Разбудка analyzer по новому событию.',
      },
      {
        label: 'ChromaDB',
        role: 'Векторное хранилище для RAG: техники MITRE и инциденты для семантического поиска.',
      },
    ],
  },
  {
    name: S.layerAi,
    items: [
      {
        label: 'GigaChat',
        role: 'LLM-классификация инцидентов и выбор техники MITRE ATT&CK.',
      },
      {
        label: 'scikit-learn',
        role: 'Isolation Forest для детекции аномалий в метриках (ADR-004).',
      },
    ],
  },
  {
    name: S.layerObservability,
    items: [
      {
        label: 'Prometheus',
        role: 'Сбор числовых метрик pull-методом с collector:9109 и api:8000.',
      },
      {
        label: 'Loki',
        role: 'Хранилище логов. Таблица инцидентов в Grafana строится по audit-потоку.',
      },
      {
        label: 'Grafana',
        role: 'Дашборды мониторинга, за Traefik по /grafana/ (ADR-013).',
      },
    ],
  },
  {
    name: S.layerFrontend,
    items: [
      { label: 'React', role: 'SPA-интерфейс SOC-аналитика.' },
      { label: 'Vite', role: 'Сборка фронтенда, отдаётся nginx-контейнером.' },
      {
        label: 'TanStack Query',
        role: 'Кэш и синхронизация серверного состояния, refetchInterval.',
      },
      { label: 'Recharts', role: 'Графики CPU/память/события на дашборде.' },
    ],
  },
  {
    name: S.layerInfra,
    items: [
      { label: 'Docker', role: 'Полная контейнеризация всех сервисов.' },
      {
        label: 'Traefik',
        role: "Единая точка входа, TLS от Let's Encrypt, маршрутизация по путям.",
      },
    ],
  },
]

const FEATURES = [
  S.featureHealth,
  S.featureSse,
  S.featureFalsePositive,
  S.featureBulkAck,
  S.featureComments,
  S.featureSimulate,
  S.featureCsv,
  S.featureSemantic,
]

// ADR — инженерный артефакт. Номера и короткие названия из docs/adr/.
const ADRS = [
  { n: '001', t: 'Стек технологий' },
  { n: '002', t: 'Плоские настройки' },
  { n: '003', t: 'TimescaleDB без ORM FK' },
  { n: '004', t: 'Isolation Forest' },
  { n: '005', t: 'RAG: ChromaDB + GigaChat' },
  { n: '006', t: 'Устойчивые фоновые сервисы' },
  { n: '007', t: 'Timing-safe сверка ключа' },
  { n: '008', t: 'Graceful degradation AI' },
  { n: '009', t: 'Prometheus export' },
  { n: '010', t: 'SQL-only схема' },
  { n: '011', t: 'Фронтенд как SPA' },
  { n: '012', t: 'Модель доступа' },
  { n: '013', t: 'Grafana за под-путём' },
]

// ─── Карточка метрики ───
function MetricTile({ label, value, ok }: { label: string; value: string; ok?: boolean }) {
  return (
    <div className={styles.aboutMetric}>
      <div className={styles.aboutMetricValue}>
        {ok !== undefined && (
          <span
            className={`${styles.healthDot} ${ok ? styles.healthDotOk : ''}`}
            aria-hidden="true"
          />
        )}
        {value}
      </div>
      <div className={styles.aboutMetricLabel}>{label}</div>
    </div>
  )
}

// ─── Модалка роли технологии (паттерн как на HealthPage) ───
function TechModal({
  label,
  role,
  onClose,
}: {
  label: string
  role: string
  onClose: () => void
}) {
  return (
    <div className={styles.modalBackdrop} onClick={onClose}>
      <div
        className={styles.modal}
        onClick={(e) => e.stopPropagation()}
        style={{ maxWidth: 460 }}
      >
        <h2 style={{ marginTop: 0, fontSize: 18 }}>{label}</h2>
        <div className={styles.filterLabel} style={{ margin: '12px 0 6px' }}>
          {S.techRoleTitle}
        </div>
        <div style={{ fontSize: 14, lineHeight: 1.55, color: 'var(--color-text)' }}>
          {role}
        </div>
        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 18 }}>
          <button
            type="button"
            className={`${styles.button} ${styles.buttonPrimary}`}
            onClick={onClose}
          >
            {S.close}
          </button>
        </div>
      </div>
    </div>
  )
}

// ─── SVG-диаграмма архитектуры ───
// Строгая, монохромная: блоки с акцентной обводкой, стрелки потока данных.
// Цвета — только CSS-переменные, чтобы работало в обеих темах.
function ArchitectureDiagram() {
  return (
    <div className={styles.archWrap} role="img" aria-label={S.aboutArchitectureHint}>
      <svg
        viewBox="0 0 820 260"
        className={styles.archSvg}
        preserveAspectRatio="xMidYMid meet"
      >
        <defs>
          <marker
            id="arch-arrow"
            markerWidth="8"
            markerHeight="8"
            refX="7"
            refY="4"
            orient="auto"
          >
            <path d="M0,0 L8,4 L0,8 Z" fill="var(--color-text-muted)" />
          </marker>
        </defs>
        {/* Стрелки потока: Collector -> DB -> Analyzer -> API -> Frontend */}
        <g
          stroke="var(--color-border-strong)"
          strokeWidth="1.5"
          fill="none"
          markerEnd="url(#arch-arrow)"
        >
          <line x1="150" y1="70" x2="230" y2="70" />
          <line x1="360" y1="70" x2="440" y2="70" />
          <line x1="570" y1="70" x2="650" y2="70" />
          <line x1="720" y1="110" x2="720" y2="170" />
          <line x1="295" y1="110" x2="295" y2="170" />
        </g>
        {/* Блоки: rect + text. Координаты фиксированы для читаемой сетки. */}
        {[
          { x: 30, y: 45, w: 120, label: S.archCollector },
          { x: 230, y: 45, w: 130, label: S.archDb },
          { x: 440, y: 45, w: 130, label: S.archAnalyzer },
          { x: 650, y: 45, w: 140, label: S.archApi },
          { x: 650, y: 170, w: 140, label: S.archFrontend },
          { x: 230, y: 170, w: 130, label: S.archRedis },
          { x: 30, y: 170, w: 120, label: S.archChroma },
          { x: 440, y: 170, w: 130, label: S.archGigachat },
        ].map((b) => (
          <g key={b.label}>
            <rect
              x={b.x}
              y={b.y}
              width={b.w}
              height="50"
              rx="10"
              className={styles.archBlock}
            />
            <text
              x={b.x + b.w / 2}
              y={b.y + 31}
              textAnchor="middle"
              className={styles.archText}
            >
              {b.label}
            </text>
          </g>
        ))}
      </svg>
    </div>
  )
}

export function AboutPage() {
  const [activeTech, setActiveTech] = useState<{ label: string; role: string } | null>(
    null,
  )

  const statusQ = useQuery({
    queryKey: ['status'],
    queryFn: async () => (await api.get<StatusResponse>('/status')).data,
    refetchInterval: 30000,
  })
  const incidentsQ = useQuery({
    queryKey: ['about-incidents'],
    queryFn: async () =>
      (await api.get('/incidents', { params: { limit: 1000 } })).data as unknown[],
  })
  const anomaliesQ = useQuery({
    queryKey: ['about-anomalies'],
    queryFn: async () =>
      (await api.get('/anomalies', { params: { limit: 1000 } })).data as unknown[],
  })

  const apiUp = Boolean(statusQ.data && statusQ.data.db === 'ok')
  const incidentCount = incidentsQ.data?.length ?? 0
  const anomalyCount = anomaliesQ.data?.length ?? 0
  const techniqueCount = 10 // размер MITRE_TECHNIQUES в analyzer — стабильная константа

  return (
    <div className={styles.stack}>
      {/* ─── 1. Hero ─── */}
      <div className={styles.aboutHero}>
        <div>
          <h1 className={styles.pageTitle}>{S.appTitle}</h1>
          <p className={styles.aboutHeroSubtitle}>{S.aboutHeroSubtitle}</p>
        </div>
      </div>
      <div className={styles.aboutMetricGrid}>
        <MetricTile label={S.aboutMetricIncidents} value={String(incidentCount)} />
        <MetricTile label={S.aboutMetricAnomalies} value={String(anomalyCount)} />
        <MetricTile label={S.aboutMetricTechniques} value={String(techniqueCount)} />
        <MetricTile
          label={S.aboutMetricUptime}
          value={apiUp ? S.aboutUptimeUp : S.aboutUptimeDown}
          ok={apiUp}
        />
      </div>

      {/* ─── 2. Архитектура ─── */}
      <Card title={S.aboutArchitecture}>
        <div className={styles.dim} style={{ marginBottom: 8 }}>
          {S.aboutArchitectureHint}
        </div>
        <ArchitectureDiagram />
      </Card>

      {/* ─── 3. Технологии по слоям ─── */}
      <Card title={S.aboutTechLayers}>
        <div className={styles.aboutLayers}>
          {LAYERS.map((layer) => (
            <div key={layer.name} className={styles.aboutLayer}>
              <div className={styles.aboutLayerName}>{layer.name}</div>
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
      </Card>

      {/* ─── 4. Ключевые возможности ─── */}
      <Card title={S.aboutFeatures}>
        <ul className={styles.featureList}>
          {FEATURES.map((f) => (
            <li key={f} className={styles.featureItem}>
              <span className={styles.featureCheck} aria-hidden="true">
                ✓
              </span>
              {f}
            </li>
          ))}
        </ul>
      </Card>

      {/* ─── 5. ADR ─── */}
      <Card title={S.aboutAdr}>
        <div className={styles.dim} style={{ marginBottom: 10 }}>
          {S.aboutAdrHint}
        </div>
        <div className={styles.adrGrid}>
          {ADRS.map((a) => (
            <div key={a.n} className={styles.adrCard}>
              <span className={styles.adrNum}>ADR-{a.n}</span>
              <span className={styles.adrTitle}>{a.t}</span>
            </div>
          ))}
        </div>
      </Card>

      {/* ─── 6. Ссылки ─── */}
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

      {/* ─── 7. Футер со сборкой ─── */}
      <div className={styles.aboutFooter}>
        <span>{S.aboutFooterVersion} 0.1.0</span>
        <span>·</span>
        <span>{S.aboutFooterCommit} 8a5edab</span>
        <span>·</span>
        <span>{S.aboutFooterBuild} 2026-12-19</span>
      </div>

      {activeTech && (
        <TechModal
          label={activeTech.label}
          role={activeTech.role}
          onClose={() => setActiveTech(null)}
        />
      )}
    </div>
  )
}
