import { useQuery } from '@tanstack/react-query'
import { S } from '../i18n/strings'
import { formatRelative } from '../lib/format'
import { api } from '../services/api'
import type { StatusResponse } from '../services/api'
import { Card, CardSkeleton, ErrorState } from '../components/ui'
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

function collectorStatus(lastSeen: string | null): HealthStatus {
  if (!lastSeen) return 'fail'
  const diffMin = (Date.now() - new Date(lastSeen).getTime()) / 60000
  if (diffMin <= 5) return 'ok'
  if (diffMin <= 30) return 'degraded'
  return 'fail'
}

function HealthCard({
  name,
  status,
  detail,
  index = 0,
}: {
  name: string
  status: HealthStatus
  detail?: string
  index?: number
}) {
  return (
    <div
      className={`${styles.healthCard} ${styles.animateIn}`}
      style={{ animationDelay: `${index * 60}ms` }}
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
    </div>
  )
}

export function HealthPage() {
  const statusQ = useQuery({
    queryKey: ['status'],
    queryFn: async () => (await api.get<StatusResponse>('/status')).data,
    refetchInterval: 15000,
  })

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

  return (
    <div className={styles.stack}>
      <div className={styles.pageHeader}>
        <h1 className={styles.pageTitle}>{S.pageHealth}</h1>
        <button type="button" className={styles.button} onClick={() => void statusQ.refetch()}>
          {S.btnRefresh}
        </button>
      </div>

      <div className={styles.healthGrid}>
        <HealthCard index={0} name={S.healthPostgres} status={st.db} detail="SELECT 1" />
        <HealthCard index={1} name={S.healthRedis} status={st.redis} detail="PING" />
        <HealthCard index={2} name={S.healthChroma} status={st.chroma} detail="/api/v1/heartbeat" />
        <HealthCard index={3} name={S.healthLlm} status={st.llm} detail="GigaChat" />
        <HealthCard index={4} name={S.healthTelegram} status={st.telegram} detail="Bot API" />
        <HealthCard
          index={5}
          name={S.healthCollector}
          status={collector}
          detail={`${formatRelative(st.collector_last_seen)} · analyzer: ${formatRelative(
            st.analyzer_last_seen,
          )}`}
        />
      </div>

      <Card>
        <div className={styles.dim}>
          collector_last_seen: {st.collector_last_seen ?? '—'} · analyzer_last_seen:{' '}
          {st.analyzer_last_seen ?? '—'}
        </div>
      </Card>
    </div>
  )
}
