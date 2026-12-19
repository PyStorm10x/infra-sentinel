import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
const GLASS_TOOLTIP_STYLE = {
  background: 'var(--color-bg-card-elev)',
  border: '1px solid var(--glass-border)',
  borderRadius: 12,
  backdropFilter: 'var(--glass-blur)',
  boxShadow: 'var(--shadow-lg)',
}
import { S } from '../i18n/strings'
import { formatDate } from '../lib/format'
import { api } from '../services/api'
import type { SecurityEvent } from '../services/api'
import {
  Card,
  CardSkeleton,
  DataTable,
  EmptyState,
  ErrorState,
  SeverityBadge,
} from '../components/ui'
import type { Column } from '../components/ui'
import styles from '../styles/app.module.css'

const EVENT_TYPES = [
  'ssh_failed_login',
  'ssh_success_login',
  'ssh_accepted_login',
  'ssh_invalid_user',
  'sudo_command',
  'session_opened',
]
const SEVERITIES = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']

export function EventsPage() {
  const [eventType, setEventType] = useState('')
  const [severity, setSeverity] = useState('')
  const [sourceIp, setSourceIp] = useState('')
  const [host, setHost] = useState('')

  const eventsQ = useQuery({
    queryKey: ['security-events', eventType, severity, sourceIp],
    queryFn: async () => {
      const params: Record<string, string | number> = { limit: 1000 }
      if (eventType) params.event_type = eventType
      if (severity) params.severity = severity
      if (sourceIp) params.source_ip = sourceIp
      return (await api.get<SecurityEvent[]>('/security/events', { params })).data
    },
    refetchInterval: 30000,
  })

  const filtered = useMemo(
    () =>
      (eventsQ.data ?? []).filter(
        (e) => !host || e.host.toLowerCase().includes(host.toLowerCase()),
      ),
    [eventsQ.data, host],
  )

  const topIps = useMemo(() => {
    const counts = new Map<string, number>()
    for (const e of filtered) {
      if (!e.source_ip) continue
      counts.set(e.source_ip, (counts.get(e.source_ip) ?? 0) + 1)
    }
    return [...counts.entries()]
      .map(([ip, value]) => ({ ip, value }))
      .sort((a, b) => b.value - a.value)
      .slice(0, 5)
  }, [filtered])

  const columns: Column<SecurityEvent>[] = [
    { key: 'id', header: S.colId, render: (e) => <span className={styles.mono}>#{e.id}</span>, sortValue: (e) => e.id },
    { key: 'time', header: S.colTime, render: (e) => formatDate(e.timestamp), sortValue: (e) => e.timestamp },
    { key: 'type', header: S.colEventType, render: (e) => <span className={styles.mono}>{e.event_type}</span>, sortValue: (e) => e.event_type },
    { key: 'severity', header: S.colSeverity, render: (e) => <SeverityBadge severity={e.severity} />, sortValue: (e) => e.severity },
    { key: 'ip', header: S.colSourceIp, render: (e) => e.source_ip ?? '—', sortValue: (e) => e.source_ip ?? '' },
    { key: 'host', header: S.colHost, render: (e) => e.host, sortValue: (e) => e.host },
    { key: 'user', header: S.colUser, render: (e) => e.user ?? '—' },
  ]

  return (
    <div className={styles.stack}>
      <div className={styles.pageHeader}>
        <h1 className={styles.pageTitle}>{S.pageEvents}</h1>
      </div>

      <div className={styles.filterBar}>
        <div className={styles.filterField}>
          <span className={styles.filterLabel}>{S.filterEventType}</span>
          <select className={styles.select} value={eventType} onChange={(e) => setEventType(e.target.value)}>
            <option value="">{S.filterAllTypes}</option>
            {EVENT_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </div>
        <div className={styles.filterField}>
          <span className={styles.filterLabel}>{S.filterSeverity}</span>
          <select className={styles.select} value={severity} onChange={(e) => setSeverity(e.target.value)}>
            <option value="">{S.filterAll}</option>
            {SEVERITIES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </div>
        <div className={styles.filterField}>
          <span className={styles.filterLabel}>{S.filterSourceIp}</span>
          <input className={styles.input} value={sourceIp} onChange={(e) => setSourceIp(e.target.value)} placeholder="203.0.113.42" />
        </div>
        <div className={styles.filterField}>
          <span className={styles.filterLabel}>{S.filterHost}</span>
          <input className={styles.input} value={host} onChange={(e) => setHost(e.target.value)} placeholder="infrasentineldev" />
        </div>
      </div>

      {eventsQ.isLoading && <CardSkeleton height={240} />}
      {eventsQ.isError && <ErrorState onRetry={() => void eventsQ.refetch()} />}

      {!eventsQ.isLoading && !eventsQ.isError && (
        <div className={`${styles.grid2} ${styles.animateIn}`}>
          <Card title={S.topSourceIps}>
            {topIps.length === 0 ? (
              <EmptyState title={S.emptyEvents} />
            ) : (
              <div className={styles.chartWrap}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={topIps} layout="vertical" margin={{ left: 20, right: 20 }}>
                    <defs>
                      <linearGradient id="grad-bar-events-page" x1="0" y1="0" x2="1" y2="0">
                        <stop offset="0%" stopColor="var(--sev-high)" stopOpacity={0.6} />
                        <stop offset="100%" stopColor="var(--sev-high)" stopOpacity={1} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" opacity={0.4} />
                    <XAxis type="number" stroke="var(--color-border)" tick={{ fill: 'var(--color-text-muted)', fontSize: 11 }} />
                    <YAxis type="category" dataKey="ip" width={110} stroke="var(--color-border)" tick={{ fill: 'var(--color-text-muted)', fontSize: 11 }} />
                    <Tooltip contentStyle={GLASS_TOOLTIP_STYLE} />
                    <Bar dataKey="value" fill="url(#grad-bar-events-page)" radius={[0, 6, 6, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>

          <Card title={S.pageEvents}>
            {filtered.length === 0 ? (
              <EmptyState title={S.emptyEvents} />
            ) : (
              <DataTable
                columns={columns}
                data={filtered}
                rowKey={(e) => e.id}
                pageSize={10}
                emptyTitle={S.emptyEvents}
              />
            )}
          </Card>
        </div>
      )}
    </div>
  )
}
