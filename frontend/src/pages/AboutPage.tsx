import { useState } from 'react'
import { S } from '../i18n/strings'
import { askDocs, type DocsEngine } from '../services/api'
import { Card } from '../components/ui'
import styles from '../styles/app.module.css'

// ─── Данные ───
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
        role: 'Кэш и шина сообщений. Pub/Sub для SSE-ленты и разбудка analyzer.',
      },
      {
        label: 'ChromaDB',
        role: 'Векторное хранилище для RAG: техники MITRE, инциденты и документация.',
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
        role: 'Сбор числовых метрик pull-методом с collector и api.',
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
        role: 'Единая точка входа, TLS от Let\u2019s Encrypt, маршрутизация по путям.',
      },
    ],
  },
]

interface Feature {
  title: string
  short: string
  detail: string
}

const FEATURES: Feature[] = [
  { title: S.featHealthTitle, short: S.featHealthShort, detail: S.featHealthDetail },
  { title: S.featSseTitle, short: S.featSseShort, detail: S.featSseDetail },
  { title: S.featFpTitle, short: S.featFpShort, detail: S.featFpDetail },
  { title: S.featBulkTitle, short: S.featBulkShort, detail: S.featBulkDetail },
  { title: S.featCommentsTitle, short: S.featCommentsShort, detail: S.featCommentsDetail },
  { title: S.featSimTitle, short: S.featSimShort, detail: S.featSimDetail },
  { title: S.featCsvTitle, short: S.featCsvShort, detail: S.featCsvDetail },
  { title: S.featSemTitle, short: S.featSemShort, detail: S.featSemDetail },
]

interface Adr {
  n: string
  title: string
  ctx: string
  sol: string
  gain: string
}

const ADRS: Adr[] = [
  { n: '001', title: S.adr001Title, ctx: S.adr001Ctx, sol: S.adr001Sol, gain: S.adr001Gain },
  { n: '002', title: S.adr002Title, ctx: S.adr002Ctx, sol: S.adr002Sol, gain: S.adr002Gain },
  { n: '003', title: S.adr003Title, ctx: S.adr003Ctx, sol: S.adr003Sol, gain: S.adr003Gain },
  { n: '004', title: S.adr004Title, ctx: S.adr004Ctx, sol: S.adr004Sol, gain: S.adr004Gain },
  { n: '005', title: S.adr005Title, ctx: S.adr005Ctx, sol: S.adr005Sol, gain: S.adr005Gain },
  { n: '006', title: S.adr006Title, ctx: S.adr006Ctx, sol: S.adr006Sol, gain: S.adr006Gain },
  { n: '007', title: S.adr007Title, ctx: S.adr007Ctx, sol: S.adr007Sol, gain: S.adr007Gain },
  { n: '008', title: S.adr008Title, ctx: S.adr008Ctx, sol: S.adr008Sol, gain: S.adr008Gain },
  { n: '009', title: S.adr009Title, ctx: S.adr009Ctx, sol: S.adr009Sol, gain: S.adr009Gain },
  { n: '010', title: S.adr010Title, ctx: S.adr010Ctx, sol: S.adr010Sol, gain: S.adr010Gain },
  { n: '011', title: S.adr011Title, ctx: S.adr011Ctx, sol: S.adr011Sol, gain: S.adr011Gain },
  { n: '012', title: S.adr012Title, ctx: S.adr012Ctx, sol: S.adr012Sol, gain: S.adr012Gain },
  { n: '013', title: S.adr013Title, ctx: S.adr013Ctx, sol: S.adr013Sol, gain: S.adr013Gain },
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
        style={{ maxWidth: 540 }}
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
      <div className={styles.dim} style={{ fontSize: 11, marginTop: 8 }}>
        Подробности →
      </div>
    </div>
  )
}

// ─── Модалка технологии (бейдж → роль) ───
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
    <InfoModal
      title={label}
      sections={[{ label: S.techRoleTitle, body: role }]}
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
  const [activeTech, setActiveTech] = useState<{ label: string; role: string } | null>(
    null,
  )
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
          </ul>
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
          </Card>
        </div>
      </div>

      {/* ─── 3. ADR: карточки → модалка Контекст/Решение/Что даёт ─── */}
      <Card title={S.aboutAdr}>
        <div className={styles.dim} style={{ marginBottom: 10 }}>
          {S.aboutAdrHint}
        </div>
        <div className={styles.infoGrid}>
          {ADRS.map((a, i) => (
            <InfoCard
              key={a.n}
              title={a.title}
              short={`ADR-${a.n}`}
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

      {activeTech && (
        <TechModal
          label={activeTech.label}
          role={activeTech.role}
          onClose={() => setActiveTech(null)}
        />
      )}
      {activeFeature && (
        <InfoModal
          title={activeFeature.title}
          subtitle={activeFeature.short}
          sections={[{ label: S.componentDetails, body: activeFeature.detail }]}
          onClose={() => setActiveFeature(null)}
        />
      )}
      {activeAdr && (
        <InfoModal
          title={`ADR-${activeAdr.n} · ${activeAdr.title}`}
          sections={[
            { label: 'Контекст', body: activeAdr.ctx },
            { label: 'Решение', body: activeAdr.sol },
            { label: 'Что это даёт', body: activeAdr.gain },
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
