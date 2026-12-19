import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { S } from '../i18n/strings'
import { formatRelative } from '../lib/format'
import { api, fetchEmbeddingProvider, setEmbeddingProvider } from '../services/api'
import type { EmbeddingProviderInfo, StatusResponse } from '../services/api'
import { Card, CardSkeleton, ErrorState, Toast } from '../components/ui'
import styles from '../styles/app.module.css'

type HealthStatus = 'ok' | 'degraded' | 'fail' | 'disabled'

const STATUS_LABEL: Record<HealthStatus, string> = {
  ok: S.statusOk,
  degraded: S.statusDegraded,
  fail: S.statusFail,
  disabled: S.statusDisabled,
}

const STATUS_CLASS: Record<HealthStatus, string> = {
  ok: styles.badgeOk,
  degraded: styles.badgeWarn,
  fail: styles.badgeFail,
  disabled: styles.badgeDisabled,
}

const DOT_CLASS: Record<HealthStatus, string> = {
  ok: styles.healthDotOk,
  degraded: styles.healthDotWarn,
  fail: '',
  disabled: styles.healthDotDisabled,
}

// Описания компонентов — вынесены отдельно, чтобы не загромождать JSX.
const COMPONENT_DESCRIPTIONS: Record<string, string> = {
  postgres: S.componentDescriptionPostgres,
  redis: S.componentDescriptionRedis,
  chroma: S.componentDescriptionChroma,
  llm: S.componentDescriptionLlm,
  telegram: S.componentDescriptionTelegram,
  collector: S.componentDescriptionCollector,
}

// Расшифровка статусов — зависит от компонента.
function getStatusDetail(status: HealthStatus, componentKey: string): string {
  const base = {
    ok: S.statusOkDetail,
    degraded: S.statusDegradedDetail,
    fail: S.statusFailDetail,
    disabled: S.statusDisabledDetail,
  }[status]

  // Специфичные пояснения для degraded-состояний
  if (status === 'degraded' && componentKey === 'llm') {
    return 'GigaChat отвечает, но часть инцидентов за последний час обработана в fallback-режиме (LLM недоступен в момент разбора).'
  }
  if (status === 'degraded' && componentKey === 'collector') {
    return 'Последние данные получены более 5 минут назад. Проверьте процесс collector.'
  }
  return base
}

function collectorStatus(lastSeen: string | null): HealthStatus {
  if (!lastSeen) return 'fail'
  const diffMin = (Date.now() - new Date(lastSeen).getTime()) / 60000
  if (diffMin <= 5) return 'ok'
  if (diffMin <= 30) return 'degraded'
  return 'fail'
}

// ─── Модалка подробностей компонента ───
function ComponentDetailModal({
  componentName,
  status,
  detail,
  description,
  statusDetail,
  onClose,
}: {
  componentName: string
  status: HealthStatus
  detail?: string
  description: string
  statusDetail: string
  onClose: () => void
}) {
  return (
    <div className={styles.modalBackdrop} onClick={onClose}>
      <div className={styles.modal} onClick={(e) => e.stopPropagation()} style={{ maxWidth: 520 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
          <h2 style={{ margin: 0, fontSize: 18 }}>{componentName}</h2>
          <span className={`${styles.badge} ${STATUS_CLASS[status]}`}>
            <span className={`${styles.badgeDot} ${DOT_CLASS[status]}`} />
            {STATUS_LABEL[status]}
          </span>
        </div>

        <div style={{ marginBottom: 16 }}>
          <div className={styles.filterLabel} style={{ marginBottom: 6 }}>{S.componentDetails}</div>
          <div style={{ fontSize: 14, lineHeight: 1.5, color: 'var(--color-text)' }}>{description}</div>
        </div>

        {detail && (
          <div style={{ marginBottom: 16 }}>
            <div className={styles.filterLabel} style={{ marginBottom: 6 }}>Техническая проверка</div>
            <code className={styles.mono} style={{ fontSize: 12, background: 'var(--bg-elev-2)', padding: '4px 8px', borderRadius: 4 }}>
              {detail}
            </code>
          </div>
        )}

        <div style={{ marginBottom: 16 }}>
          <div className={styles.filterLabel} style={{ marginBottom: 6 }}>Что означает статус</div>
          <div style={{ fontSize: 13, lineHeight: 1.5, color: 'var(--color-text-muted)' }}>{statusDetail}</div>
        </div>

        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 20 }}>
          <button type="button" className={`${styles.button} ${styles.buttonPrimary}`} onClick={onClose}>
            {S.componentClose}
          </button>
        </div>
      </div>
    </div>
  )
}

// ─── Карточка компонента (кликабельная) ───
function HealthCard({
  componentKey,
  name,
  status,
  detail,
  description,
  index = 0,
}: {
  componentKey: string
  name: string
  status: HealthStatus
  detail?: string
  description: string
  index?: number
}) {
  const [open, setOpen] = useState(false)
  const statusDetail = getStatusDetail(status, componentKey)

  return (
    <>
      <div
        className={`${styles.healthCard} ${styles.animateIn} ${styles.cardInteractive}`}
        style={{ animationDelay: `${index * 60}ms`, cursor: 'pointer' }}
        onClick={() => setOpen(true)}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') setOpen(true) }}
        aria-label={`${name}: ${STATUS_LABEL[status]}. Нажмите для подробностей.`}
      >
        <div className={styles.healthCardTop}>
          <span className={styles.healthCardName}>
            <span
              className={`${styles.healthDot} ${DOT_CLASS[status]}`}
              aria-hidden="true"
            />
            <strong>{name}</strong>
          </span>
          <span className={`${styles.badge} ${STATUS_CLASS[status]}`}>{STATUS_LABEL[status]}</span>
        </div>
        {detail && <div className={styles.dim}>{detail}</div>}
        <div className={styles.dim} style={{ marginTop: 8, fontSize: 11 }}>
          Нажмите для подробностей →
        </div>
      </div>

      {open && (
        <ComponentDetailModal
          componentName={name}
          status={status}
          detail={detail}
          description={description}
          statusDetail={statusDetail}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  )
}

// ─── Карточка Embedding Provider ───
function EmbedderCard({
  data,
  onSwitch,
  isPending,
}: {
  data: EmbeddingProviderInfo
  onSwitch: (provider: 'gigachat' | 'local') => void
  isPending: boolean
}) {
  return (
    <div className={`${styles.healthCard} ${styles.animateIn}`} style={{ animationDelay: '360ms' }}>
      <div className={styles.healthCardTop}>
        <span className={styles.healthCardName}>
          <span className={`${styles.healthDot} ${styles.healthDotOk}`} aria-hidden="true" />
          <strong>{S.healthEmbedder}</strong>
        </span>
        <span className={`${styles.badge} ${styles.badgeOk}`}>
          {data.provider === 'local' ? S.embedderLocal : S.embedderGigachat}
        </span>
      </div>
      <div className={styles.dim} style={{ marginTop: 8 }}>
        {S.healthEmbedderDetail}
      </div>
      <div style={{ display: 'flex', gap: 8, marginTop: 12, fontSize: 12 }}>
        <span className={styles.dim}>{S.embedderModel}: <span className={styles.mono}>{data.model}</span></span>
        <span className={styles.dim} style={{ marginLeft: 12 }}>{S.embedderDimension}: <span className={styles.mono}>{data.dimension}</span></span>
      </div>
      <div className={styles.row} style={{ marginTop: 12, justifyContent: 'flex-end' }}>
        <button
          type="button"
          className={`${styles.button} ${data.provider === 'gigachat' ? styles.buttonActive : ''}`}
          onClick={() => onSwitch('gigachat')}
          disabled={isPending || data.provider === 'gigachat'}
        >
          {S.embedderSwitchToGigachat}
        </button>
        <button
          type="button"
          className={`${styles.button} ${data.provider === 'local' ? styles.buttonActive : ''}`}
          onClick={() => onSwitch('local')}
          disabled={isPending || data.provider === 'local'}
        >
          {S.embedderSwitchToLocal}
        </button>
      </div>
      <div className={styles.dim} style={{ marginTop: 8, fontSize: 12 }}>
        {S.embedderReindexHint}
      </div>
    </div>
  )
}

// ─── Главная страница ───
export function HealthPage() {
  const [toast, setToast] = useState('')
  const statusQ = useQuery({
    queryKey: ['status'],
    queryFn: async () => (await api.get<StatusResponse>('/status')).data,
    refetchInterval: 15000,
  })

  const embedderQ = useQuery({
    queryKey: ['embedding-provider'],
    queryFn: async () => (await fetchEmbeddingProvider()).data,
    refetchInterval: 30000,
  })

  const switchEmbedder = useMutation({
    mutationFn: async (provider: 'gigachat' | 'local') =>
      setEmbeddingProvider({
        provider,
        model: 'intfloat/multilingual-e5-large',
      }),
    onSuccess: (_, provider) => {
      setToast(provider === 'local' ? S.embedderSwitchedLocal : S.embedderSwitchedGigachat)
      void embedderQ.refetch()
    },
    onError: () => {
      setToast(S.embedderSwitchFailed)
    },
  })

  const handleAuthError = (err: unknown) => {
    if (axios.isAxiosError(err) && err.response?.status === 401) {
      setToast('Требуется API-ключ для переключения')
    }
  }

  if (statusQ.isLoading) {
    return (
      <div className={styles.stack}>
        <h1 className={styles.pageTitle}>{S.pageHealth}</h1>
        <div className={styles.healthGrid}>
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <CardSkeleton key={i} height={40} />
          ))}
        </div>
      </div>
    )
  }

  if (statusQ.isError || !statusQ.data) {
    return <ErrorState onRetry={() => void statusQ.refetch()} />
  }

  const st = statusQ.data
  const collector = collectorStatus(st.collector_last_seen)

  // Массив компонентов для рендера — порядок определяет позицию в сетке.
  const components = [
    { key: 'postgres', name: S.healthPostgres, status: st.db, detail: 'SELECT 1' },
    { key: 'redis', name: S.healthRedis, status: st.redis, detail: 'PING' },
    { key: 'chroma', name: S.healthChroma, status: st.chroma, detail: '/api/v1/heartbeat' },
    { key: 'llm', name: S.healthLlm, status: st.llm, detail: 'GigaChat' },
    { key: 'telegram', name: S.healthTelegram, status: st.telegram, detail: 'Bot API' },
    { key: 'collector', name: S.healthCollector, status: collector, detail: `${formatRelative(st.collector_last_seen)} · analyzer: ${formatRelative(st.analyzer_last_seen)}` },
  ]

  return (
    <div className={styles.stack}>
      <div className={styles.pageHeader}>
        <h1 className={styles.pageTitle}>{S.pageHealth}</h1>
        <button type="button" className={styles.button} onClick={() => { void statusQ.refetch(); void embedderQ.refetch() }}>
          {S.btnRefresh}
        </button>
      </div>

      <div className={styles.healthGrid}>
        {components.map((c, i) => (
          <HealthCard
            key={c.key}
            componentKey={c.key}
            name={c.name}
            status={c.status}
            detail={c.detail}
            description={COMPONENT_DESCRIPTIONS[c.key] || ''}
            index={i}
          />
        ))}

        {/* Карточка Embedding Provider — только если данные загружены */}
        {embedderQ.data && (
          <EmbedderCard
            data={embedderQ.data}
            onSwitch={(provider) => {
              try {
                switchEmbedder.mutate(provider, { onError: handleAuthError })
              } catch (err) {
                handleAuthError(err)
              }
            }}
            isPending={switchEmbedder.isPending}
          />
        )}
        {embedderQ.isLoading && <CardSkeleton height={40} />}
        {embedderQ.isError && (
          <div className={styles.healthCard} style={{ opacity: 0.6 }}>
            <div className={styles.healthCardTop}>
              <span className={styles.healthCardName}>
                <span className={`${styles.healthDot}`} aria-hidden="true" />
                <strong>{S.healthEmbedder}</strong>
              </span>
              <span className={`${styles.badge} ${styles.badgeFail}`}>{S.statusFail}</span>
            </div>
            <div className={styles.dim}>Не удалось загрузить провайдер эмбеддингов</div>
          </div>
        )}
      </div>

      {/* Техническая сводка — для разработчиков */}
      <Card>
        <div className={styles.dim} style={{ fontSize: 12, fontFamily: 'var(--mono)' }}>
          collector_last_seen: {st.collector_last_seen ?? '—'} · analyzer_last_seen: {st.analyzer_last_seen ?? '—'}
        </div>
      </Card>

      <Toast message={toast} onClose={() => setToast('')} />
    </div>
  )
}