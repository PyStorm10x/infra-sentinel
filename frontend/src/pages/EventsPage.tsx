import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { S } from '../i18n/strings'
import { formatDate, formatNumber, formatTime, rangeStart } from '../lib/format'
import type { TimeRange } from '../lib/format'
import { api } from '../services/api'
import type { SecurityEvent } from '../services/api'
import {
  AiInsightCard,
  Card,
  CardSkeleton,
  DataTable,
  EmptyState,
  ErrorState,
  KpiCard,
  SeverityBadge,
  TimeRangePicker,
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
// Collector маппит часть событий в WARNING/INFO — учитываем их и в фильтре,
// и в разрезе критичности, иначе pie-диаграмма для реальных событий остаётся пустой.
const SEVERITY_ORDER = ['INFO', 'WARNING', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
const SEVERITY_COLORS: Record<string, string> = {
  INFO: 'var(--color-accent)',
  WARNING: 'var(--warn)',
  LOW: 'var(--sev-low)',
  MEDIUM: 'var(--sev-medium)',
  HIGH: 'var(--sev-high)',
  CRITICAL: 'var(--sev-critical)',
}
const HOURS_BY_RANGE: Record<TimeRange, number> = {
  '1h': 1,
  '6h': 6,
  '24h': 24,
  '7d': 168,
}
const BUCKET_MS: Record<TimeRange, number> = {
  '1h': 5 * 60 * 1000,
  '6h': 30 * 60 * 1000,
  '24h': 60 * 60 * 1000,
  '7d': 6 * 60 * 60 * 1000,
}

const GLASS_TOOLTIP_STYLE = {
  background: 'var(--color-bg-card-elev)',
  border: '1px solid var(--glass-border)',
  borderRadius: 12,
  backdropFilter: 'var(--glass-blur)',
  boxShadow: 'var(--shadow-lg)',
}

// Длинные IPv6-адреса не помещаются на оси — сокращаем середину.
const shortIp = (ip: string) =>
  ip.length > 15 ? `${ip.slice(0, 6)}…${ip.slice(-4)}` : ip

// Подпись типа события в несколько строк по '_' — чтобы вертикальные столбцы
// читались без наклона текста.
function EventTypeTick({
  x,
  y,
  payload,
}: {
  x?: number | string
  y?: number | string
  payload?: { value?: string | number }
}) {
  const parts = String(payload?.value ?? '').split('_')
  return (
    <g transform={`translate(${Number(x)},${Number(y)})`}>
      {parts.map((part, i) => (
        <text
          key={i}
          x={0}
          y={12 + i * 11}
          textAnchor="middle"
          fill="var(--color-text-muted)"
          fontSize={10}
        >
          {part}
        </text>
      ))}
    </g>
  )
}

export function EventsPage() {
  const [range, setRange] = useState<TimeRange>('24h')
  const [eventType, setEventType] = useState('')
  const [severity, setSeverity] = useState('')
  const [sourceIp, setSourceIp] = useState('')
  const [host, setHost] = useState('')

  const hours = HOURS_BY_RANGE[range]
  const startMs = useMemo(() => rangeStart(range).getTime(), [range])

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
        (e) =>
          (!host || e.host.toLowerCase().includes(host.toLowerCase())) &&
          new Date(e.timestamp).getTime() >= startMs,
      ),
    [eventsQ.data, host, startMs],
  )

  const typeCounts = useMemo(() => {
    const counts = new Map<string, number>()
    for (const e of filtered) {
      counts.set(e.event_type, (counts.get(e.event_type) ?? 0) + 1)
    }
    return [...counts.entries()]
      .map(([name, value]) => ({ name, value }))
      .sort((a, b) => b.value - a.value)
  }, [filtered])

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

  const timeline = useMemo(() => {
    const bucketMs = BUCKET_MS[range]
    const counts = new Map<number, number>()
    for (const e of filtered) {
      const t = new Date(e.timestamp).getTime()
      const bucket = Math.floor(t / bucketMs) * bucketMs
      counts.set(bucket, (counts.get(bucket) ?? 0) + 1)
    }
    return [...counts.entries()]
      .sort((a, b) => a[0] - b[0])
      .map(([bucket, value]) => ({ time: new Date(bucket).toISOString(), value }))
  }, [filtered, range])

  const bySeverity = useMemo(() => {
    const counts = new Map<string, number>()
    for (const e of filtered) {
      const sev = e.severity || 'UNKNOWN'
      counts.set(sev, (counts.get(sev) ?? 0) + 1)
    }
    const known = SEVERITY_ORDER.filter((sev) => (counts.get(sev) ?? 0) > 0)
    const extra = [...counts.keys()].filter((sev) => !SEVERITY_ORDER.includes(sev))
    return [...known, ...extra].map((sev) => ({
      name: sev,
      value: counts.get(sev) ?? 0,
    }))
  }, [filtered])

  const total = filtered.length
  const uniqueIps = useMemo(
    () => new Set(filtered.map((e) => e.source_ip).filter(Boolean)).size,
    [filtered],
  )
  const highCritical = useMemo(
    () => filtered.filter((e) => e.severity === 'HIGH' || e.severity === 'CRITICAL').length,
    [filtered],
  )
  const topType = typeCounts[0]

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
        <TimeRangePicker value={range} onChange={setRange} />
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
            {SEVERITY_ORDER.map((s) => (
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
        <>
          <div className={styles.kpiGrid}>
            {[
              <KpiCard
                key="total"
                label={S.eventsTotal}
                value={formatNumber(total, 0)}
                accent="var(--color-accent)"
              />,
              <KpiCard
                key="ips"
                label={S.eventsUniqueIps}
                value={formatNumber(uniqueIps, 0)}
                accent="var(--color-network)"
              />,
              <KpiCard
                key="high"
                label={S.eventsHighCritical}
                value={formatNumber(highCritical, 0)}
                accent="var(--sev-high)"
              />,
              <KpiCard
                key="top"
                label={S.eventsTopType}
                value={topType ? formatNumber(topType.value, 0) : '—'}
                hint={topType?.name}
                accent="var(--color-memory)"
              />,
            ].map((card, i) => (
              <div
                key={i}
                className={`${styles.kpiCell} ${styles.animateIn}`}
                style={{ animationDelay: `${i * 80}ms` }}
              >
                {card}
              </div>
            ))}
          </div>

          <AiInsightCard
            scope="events"
            hours={hours}
            title={S.aiEventsTitle}
            hint={S.aiEventsHint}
          />

          <div className={`${styles.grid2} ${styles.animateIn}`}>
            <Card title={S.eventsByTypeTitle}>
              {typeCounts.length === 0 ? (
                <EmptyState title={S.emptyEvents} />
              ) : (
                <div className={styles.chartWrap}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={typeCounts} margin={{ top: 8, right: 8, left: 0, bottom: 4 }}>
                      <defs>
                        <linearGradient id="grad-bar-types" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="var(--color-accent)" stopOpacity={1} />
                          <stop offset="100%" stopColor="var(--color-accent)" stopOpacity={0.45} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid
                        strokeDasharray="3 3"
                        stroke="var(--color-border)"
                        opacity={0.4}
                        vertical={false}
                      />
                      <XAxis
                        dataKey="name"
                        interval={0}
                        height={48}
                        tick={<EventTypeTick />}
                        stroke="var(--color-border)"
                      />
                      <YAxis
                        width={36}
                        allowDecimals={false}
                        stroke="var(--color-border)"
                        tick={{ fill: 'var(--color-text-muted)', fontSize: 11 }}
                      />
                      <Tooltip
                        contentStyle={GLASS_TOOLTIP_STYLE}
                        cursor={{ fill: 'var(--color-accent-soft)' }}
                      />
                      <Bar
                        dataKey="value"
                        fill="url(#grad-bar-types)"
                        radius={[6, 6, 0, 0]}
                        maxBarSize={48}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>

            <Card title={S.topSourceIps}>
              {topIps.length === 0 ? (
                <EmptyState title={S.emptyEvents} />
              ) : (
                <div className={styles.chartWrap}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={topIps} margin={{ top: 8, right: 8, left: 0, bottom: 8 }}>
                      <defs>
                        <linearGradient id="grad-bar-ips-events" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="var(--sev-high)" stopOpacity={1} />
                          <stop offset="100%" stopColor="var(--sev-high)" stopOpacity={0.45} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid
                        strokeDasharray="3 3"
                        stroke="var(--color-border)"
                        opacity={0.4}
                        vertical={false}
                      />
                      <XAxis
                        dataKey="ip"
                        interval={0}
                        tickFormatter={(v) => shortIp(String(v))}
                        tick={{ fill: 'var(--color-text-muted)', fontSize: 10 }}
                        height={28}
                        stroke="var(--color-border)"
                      />
                      <YAxis
                        width={36}
                        allowDecimals={false}
                        stroke="var(--color-border)"
                        tick={{ fill: 'var(--color-text-muted)', fontSize: 11 }}
                      />
                      <Tooltip
                        contentStyle={GLASS_TOOLTIP_STYLE}
                        cursor={{ fill: 'var(--color-accent-soft)' }}
                      />
                      <Bar
                        dataKey="value"
                        fill="url(#grad-bar-ips-events)"
                        radius={[6, 6, 0, 0]}
                        maxBarSize={56}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>
          </div>

          <div className={styles.grid2}>
            <Card title={S.eventsOverTime}>
              {timeline.length === 0 ? (
                <EmptyState title={S.emptyEvents} />
              ) : (
                <div className={styles.chartWrap}>
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={timeline}>
                      <defs>
                        <linearGradient id="grad-area-events-time" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="var(--color-accent)" stopOpacity={0.4} />
                          <stop offset="100%" stopColor="var(--color-accent)" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" opacity={0.4} />
                      <XAxis
                        dataKey="time"
                        tickFormatter={(v) => formatTime(String(v))}
                        stroke="var(--color-border)"
                        tick={{ fill: 'var(--color-text-muted)', fontSize: 11 }}
                        minTickGap={30}
                      />
                      <YAxis
                        width={36}
                        allowDecimals={false}
                        stroke="var(--color-border)"
                        tick={{ fill: 'var(--color-text-muted)', fontSize: 11 }}
                      />
                      <Tooltip
                        labelFormatter={(v) => formatDate(String(v))}
                        contentStyle={GLASS_TOOLTIP_STYLE}
                      />
                      <Area
                        type="monotone"
                        dataKey="value"
                        name={S.pageEvents}
                        stroke="var(--color-accent)"
                        strokeWidth={2.5}
                        fill="url(#grad-area-events-time)"
                        dot={false}
                        activeDot={{ r: 5, strokeWidth: 2, stroke: 'var(--color-bg-card)' }}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>

            <Card title={S.eventsBySeverityTitle}>
              {total === 0 ? (
                <EmptyState title={S.emptyEvents} />
              ) : (
                <div className={styles.chartWrap}>
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={bySeverity}
                        dataKey="value"
                        nameKey="name"
                        innerRadius={58}
                        outerRadius={92}
                        paddingAngle={2}
                      >
                        {bySeverity.map((d) => (
                          <Cell
                            key={d.name}
                            fill={SEVERITY_COLORS[d.name] ?? 'var(--text-dim)'}
                            opacity={d.value > 0 ? 1 : 0.18}
                          />
                        ))}
                      </Pie>
                      <Tooltip contentStyle={GLASS_TOOLTIP_STYLE} />
                      <Legend />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Card>
          </div>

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
        </>
      )}
    </div>
  )
}
