import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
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
import { api, fetchMetricsAggregate, isDemoMode } from '../services/api'
import type { AggregatePoint, Anomaly, Incident, Metric, SecurityEvent, Severity } from '../services/api'
import { useIncidentStream } from '../hooks/useIncidentStream'
import {
  ApiKeyGate,
  Card,
  CardSkeleton,
  DataTable,
  EmptyState,
  ErrorState,
  KpiCard,
  SeverityBadge,
  StatusBadge,
  TimeRangePicker,
  Toast,
} from '../components/ui'
import type { Column } from '../components/ui'
import styles from '../styles/app.module.css'

const SEVERITIES: Severity[] = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
const SEVERITY_COLORS: Record<Severity, string> = {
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
const CPU_COLORS = [
  'var(--color-cpu)',
  'var(--color-memory)',
  'var(--color-network)',
  'var(--color-disk)',
  'var(--color-accent)',
]
const MEMORY_COLORS = [
  'var(--color-memory)',
  'var(--color-cpu)',
  'var(--color-network)',
  'var(--color-disk)',
  'var(--color-accent)',
]
type SourceFilter = 'collector' | 'demo' | 'all'
const SOURCE_OPTIONS: { value: SourceFilter; label: string }[] = [
  { value: 'collector', label: 'Реальные' },
  { value: 'demo', label: 'Демо' },
  { value: 'all', label: 'Все' },
]

type ChartPoint = { time: string; [key: string]: string | number }

// id для SVG-градиента: хост может содержать точки/двоеточия, которые ломают
// url(#...) в некоторых браузерах, поэтому оставляем только безопасные символы.
const gradId = (prefix: string, host: string) => `grad-${prefix}-${host.replace(/[^a-zA-Z0-9_-]/g, '-')}`

// Единый стиль всплывающей подсказки для всех графиков (стекло + глубокая тень).
const GLASS_TOOLTIP_STYLE = {
  background: 'var(--color-bg-card-elev)',
  border: '1px solid var(--glass-border)',
  borderRadius: 12,
  backdropFilter: 'var(--glass-blur)',
  boxShadow: 'var(--shadow-lg)',
}

function buildAggregateSeries(points: AggregatePoint[]): ChartPoint[] {
  const map = new Map<string, ChartPoint>()
  for (const p of points) {
    const row = map.get(p.bucket) ?? { time: p.bucket }
    row[p.host] = p.value
    map.set(p.bucket, row)
  }
  return [...map.values()].sort((a, b) => String(a.time).localeCompare(String(b.time)))
}

type TooltipEntry = { name?: string | number; value?: string | number; color?: string }

function ChartTooltip({
  active,
  payload,
  label,
  cores,
}: {
  active?: boolean
  payload?: TooltipEntry[]
  label?: string | number
  cores?: number
}) {
  if (!active || !payload?.length) return null
  return (
    <div
      style={{
        background: 'var(--color-bg-card-elev)',
        border: '1px solid var(--glass-border)',
        borderRadius: 12,
        padding: '10px 14px',
        backdropFilter: 'var(--glass-blur)',
        boxShadow: 'var(--shadow-lg)',
      }}
    >
      <div style={{ fontSize: 12, color: 'var(--color-text-muted)', marginBottom: 4 }}>
        {formatDate(String(label))}
      </div>
      {payload.map((entry, idx) => (
        <div
          key={`${entry.name}-${idx}`}
          style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12 }}
        >
          <span
            style={{
              width: 8,
              height: 8,
              borderRadius: '50%',
              background: entry.color ?? 'var(--color-accent)',
            }}
          />
          <span style={{ color: 'var(--color-text-muted)' }}>{entry.name}</span>
          <span style={{ color: 'var(--color-text)', fontVariantNumeric: 'tabular-nums' }}>
            {typeof entry.value === 'number' ? formatNumber(entry.value) : entry.value}
          </span>
          {cores !== undefined && typeof entry.value === 'number' && (
            <span style={{ color: 'var(--color-text-muted)', fontSize: 11 }}>
              ≈ {formatNumber((entry.value / 100) * cores, 2)} {S.cpuCoresLabel}
            </span>
          )}
        </div>
      ))}
    </div>
  )
}

// Плавно «докручивает» число до нового значения. При prefers-reduced-motion
// анимация отключается — значение показывается сразу.
function AnimatedValue({
  value,
  duration = 800,
  decimals = 0,
}: {
  value: number
  duration?: number
  decimals?: number
}) {
  const [display, setDisplay] = useState(0)
  const fromRef = useRef(0)

  useEffect(() => {
    const reduce =
      typeof window !== 'undefined' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches
    if (reduce) {
      setDisplay(value)
      fromRef.current = value
      return
    }
    const start = fromRef.current
    const diff = value - start
    if (diff === 0) {
      setDisplay(value)
      return
    }
    let raf = 0
    const startTime = performance.now()
    const tick = (now: number) => {
      const progress = Math.min((now - startTime) / duration, 1)
      const eased = 1 - Math.pow(1 - progress, 3)
      setDisplay(start + diff * eased)
      if (progress < 1) raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    fromRef.current = value
    return () => cancelAnimationFrame(raf)
  }, [value, duration])

  return <>{formatNumber(display, decimals)}</>
}

export function DashboardPage() {
  const [range, setRange] = useState<TimeRange>('24h')
  const [sourceFilter, setSourceFilter] = useState<SourceFilter>('collector')
  const [toast, setToast] = useState('')
  const [keyGate, setKeyGate] = useState(false)
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const startIso = useMemo(() => rangeStart(range).toISOString(), [range])
  const start24h = useMemo(() => rangeStart('24h').toISOString(), [])
  const hours = HOURS_BY_RANGE[range]
  const sourceParam = sourceFilter === 'all' ? undefined : sourceFilter

  const incidentsQ = useQuery({
    queryKey: ['incidents'],
    queryFn: async () => (await api.get<Incident[]>('/incidents', { params: { limit: 1000 } })).data,
    refetchInterval: 30000,
  })

  const cpuQ = useQuery({
    queryKey: ['dashboard-cpu', hours, sourceFilter],
    queryFn: async () =>
      (
        await fetchMetricsAggregate({
          metric_name: 'cpu.percent',
          hours,
          source: sourceParam,
        })
      ).data,
    refetchInterval: 30000,
  })

  const memQ = useQuery({
    queryKey: ['dashboard-memory', hours, sourceFilter],
    queryFn: async () =>
      (
        await fetchMetricsAggregate({
          metric_name: 'memory.percent',
          hours,
          source: sourceParam,
        })
      ).data,
    refetchInterval: 30000,
  })

  // Число ядер: метрики cpu.count в коллекторе нет, но per-core метрики
  // содержат метку core — по числу уникальных значений и узнаём количество.
  const coresQ = useQuery({
    queryKey: ['dashboard-cpu-cores', sourceFilter],
    queryFn: async () =>
      (
        await api.get<Metric[]>('/metrics', {
          params: { metric_name: 'cpu.percent.per_core', limit: 512 },
        })
      ).data,
    refetchInterval: 60000,
  })

  // Load average: метрика system.load_average хранит три записи за цикл
  // (period = 1m/5m/15m). Aggregate их усредняет, поэтому берём свежую
  // запись именно с period=1m.
  const loadQ = useQuery({
    queryKey: ['dashboard-load-1m', sourceFilter],
    queryFn: async () =>
      (
        await api.get<Metric[]>('/metrics', {
          params: { metric_name: 'system.load_average', limit: 300 },
        })
      ).data,
    refetchInterval: 30000,
  })

  const eventsQ = useQuery({
    queryKey: ['dashboard-events', startIso],
    queryFn: async () =>
      (await api.get<SecurityEvent[]>('/security/events', { params: { limit: 1000 } })).data,
    refetchInterval: 30000,
  })

  const anomaliesQ = useQuery({
    queryKey: ['anomalies'],
    queryFn: async () => (await api.get<Anomaly[]>('/anomalies', { params: { limit: 1000 } })).data,
    refetchInterval: 30000,
  })

  useIncidentStream(() => {
    void queryClient.invalidateQueries({ queryKey: ['incidents'] })
  })

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(''), 3500)
    return () => clearTimeout(timer)
  }, [toast])

  const simulate = useMutation({
    mutationFn: async () => api.post('/incidents/simulate', {}),
    onSuccess: () => {
      setToast(S.toastSimulated)
      void queryClient.invalidateQueries({ queryKey: ['incidents'] })
    },
    onError: (err) => {
      if (axios.isAxiosError(err) && err.response?.status === 401) setKeyGate(true)
    },
  })

  const incidents = incidentsQ.data ?? []
  const events = eventsQ.data ?? []
  const anomalies = anomaliesQ.data ?? []
  const inRange = (iso: string, start: string) => new Date(iso).getTime() >= new Date(start).getTime()

  const kpiOpen = incidents.filter((i) => i.status === 'OPEN').length
  const kpiCritical = incidents.filter(
    (i) => i.severity === 'CRITICAL' && inRange(i.timestamp, start24h),
  ).length
  const kpiAnomalies = anomalies.filter((a) => inRange(a.timestamp, start24h)).length
  const kpiHosts = new Set((cpuQ.data ?? []).map((p) => p.host)).size

  const cores = useMemo(() => {
    const rows = (coresQ.data ?? []).filter(
      (m) => sourceFilter === 'all' || m.labels?.source === sourceFilter,
    )
    const ids = new Set(
      rows
        .map((m) => m.labels?.core)
        .filter((c) => c !== undefined && c !== null)
        .map((c) => String(c)),
    )
    return ids.size > 0 ? ids.size : undefined
  }, [coresQ.data, sourceFilter])

  const load1m = useMemo(() => {
    const rows = (loadQ.data ?? []).filter(
      (m) =>
        m.labels?.period === '1m' &&
        (sourceFilter === 'all' || m.labels?.source === sourceFilter),
    )
    // Список приходит от свежих к старым — первая запись и есть актуальная.
    return rows.length > 0 ? rows[0].value : undefined
  }, [loadQ.data, sourceFilter])

  const cpuSeries = useMemo(() => buildAggregateSeries(cpuQ.data ?? []), [cpuQ.data])
  const memSeries = useMemo(() => buildAggregateSeries(memQ.data ?? []), [memQ.data])
  const cpuHosts = useMemo(
    () => Array.from(new Set((cpuQ.data ?? []).map((p) => p.host))),
    [cpuQ.data],
  )
  const memHosts = useMemo(
    () => Array.from(new Set((memQ.data ?? []).map((p) => p.host))),
    [memQ.data],
  )

  const severityData = useMemo(() => {
    const counts: Record<string, number> = { LOW: 0, MEDIUM: 0, HIGH: 0, CRITICAL: 0 }
    for (const inc of incidents) {
      if (inRange(inc.timestamp, startIso) && inc.severity in counts) counts[inc.severity] += 1
    }
    return SEVERITIES.map((sev) => ({ name: sev, value: counts[sev] })).filter((d) => d.value > 0)
  }, [incidents, startIso])

  const eventsByType = useMemo(() => {
    const counts = new Map<string, number>()
    for (const ev of events) {
      if (!inRange(ev.timestamp, startIso)) continue
      counts.set(ev.event_type, (counts.get(ev.event_type) ?? 0) + 1)
    }
    return [...counts.entries()]
      .map(([name, value]) => ({ name, value }))
      .sort((a, b) => b.value - a.value)
      .slice(0, 5)
  }, [events, startIso])

  const topIps = useMemo(() => {
    const counts = new Map<string, number>()
    for (const ev of events) {
      if (ev.event_type !== 'ssh_failed_login' || !ev.source_ip) continue
      if (!inRange(ev.timestamp, startIso)) continue
      counts.set(ev.source_ip, (counts.get(ev.source_ip) ?? 0) + 1)
    }
    return [...counts.entries()]
      .map(([ip, value]) => ({ ip, value }))
      .sort((a, b) => b.value - a.value)
      .slice(0, 5)
  }, [events, startIso])

  const recentIncidents = useMemo(
    () =>
      [...incidents]
        .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime())
        .slice(0, 8),
    [incidents],
  )

  const incidentColumns: Column<Incident>[] = [
    { key: 'id', header: S.colId, render: (i) => <span className={styles.mono}>#{i.id}</span>, sortValue: (i) => i.id },
    { key: 'time', header: S.colTime, render: (i) => formatDate(i.timestamp), sortValue: (i) => i.timestamp },
    { key: 'title', header: S.colTitle, render: (i) => i.title },
    { key: 'severity', header: S.colSeverity, render: (i) => <SeverityBadge severity={i.severity} />, sortValue: (i) => i.severity },
    { key: 'status', header: S.colStatus, render: (i) => <StatusBadge status={i.status} /> },
  ]

  const loading = incidentsQ.isLoading || cpuQ.isLoading || memQ.isLoading
  const error = incidentsQ.isError || cpuQ.isError || memQ.isError

  if (loading) {
    return (
      <div className={styles.stack}>
        <div className={styles.kpiGrid}>
          {[0, 1, 2, 3].map((i) => (
            <CardSkeleton key={i} height={40} />
          ))}
        </div>
        <div className={styles.grid2}>
          <CardSkeleton height={240} />
          <CardSkeleton height={240} />
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <ErrorState
        onRetry={() => {
          void incidentsQ.refetch()
          void cpuQ.refetch()
          void memQ.refetch()
        }}
      />
    )
  }

  return (
    <div className={styles.stack}>
      <div className={styles.pageHeader}>
        <h1 className={styles.pageTitle}>{S.pageDashboard}</h1>
        <div className={styles.pageActions}>
          <span className={styles.filterLabel}>Данные:</span>
          <div className={styles.segmented} role="group" aria-label="Источник данных">
            {SOURCE_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                className={`${styles.segmentedButton} ${
                  sourceFilter === opt.value ? styles.segmentedButtonActive : ''
                }`}
                onClick={() => setSourceFilter(opt.value)}
              >
                {opt.label}
              </button>
            ))}
          </div>
          <TimeRangePicker value={range} onChange={setRange} />
          {isDemoMode() && (
            <button
              type="button"
              className={`${styles.button} ${styles.buttonPrimary}`}
              onClick={() => simulate.mutate()}
              disabled={simulate.isPending}
            >
              {S.btnSimulate}
            </button>
          )}
        </div>
      </div>

      <div className={styles.kpiGrid}>
        {[
          <KpiCard
            key="open"
            label={S.kpiOpen}
            value={<AnimatedValue value={kpiOpen} />}
            accent="var(--sev-critical)"
          />,
          <KpiCard
            key="critical"
            label={S.kpiCritical}
            value={<AnimatedValue value={kpiCritical} />}
            accent="var(--sev-high)"
          />,
          <KpiCard
            key="anomalies"
            label={S.kpiAnomalies}
            value={<AnimatedValue value={kpiAnomalies} />}
            accent="var(--sev-medium)"
          />,
          <KpiCard
            key="hosts"
            label={S.kpiHosts}
            value={<AnimatedValue value={kpiHosts} />}
            accent="var(--color-accent)"
          />,
          ...(load1m !== undefined
            ? [
                <KpiCard
                  key="load"
                  label={S.cpuLoadAvg}
                  value={<AnimatedValue value={load1m} decimals={2} />}
                  hint={
                    cores ? `1.0 ≈ ${Math.round(100 / cores)}% на ${cores} ядрах` : undefined
                  }
                  accent="var(--color-cpu)"
                />,
              ]
            : []),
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

      <div className={styles.grid2}>
        <Card title={S.chartCpu}>
          <div style={{ fontSize: 12, color: 'var(--color-text-muted)', marginBottom: 8 }}>
            {S.cpuScaleHint.replace('{n}', cores ? String(cores) : 'всем')}
          </div>
          {cpuSeries.length === 0 ? (
            <EmptyState title={S.emptyRange} />
          ) : (
            <div className={styles.chartWrap}>
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={cpuSeries}>
                  {/* Recharts v3 не экспортирует Defs/LinearGradient — используются
                      нативные SVG-элементы внутри того же <svg>. */}
                  <defs>
                    {cpuHosts.map((host, idx) => (
                      <linearGradient
                        key={host}
                        id={gradId('cpu', host)}
                        x1="0"
                        y1="0"
                        x2="0"
                        y2="1"
                      >
                        <stop
                          offset="0%"
                          stopColor={CPU_COLORS[idx % CPU_COLORS.length]}
                          stopOpacity={0.4}
                        />
                        <stop
                          offset="100%"
                          stopColor={CPU_COLORS[idx % CPU_COLORS.length]}
                          stopOpacity={0}
                        />
                      </linearGradient>
                    ))}
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" opacity={0.4} />
                  <XAxis dataKey="time" tickFormatter={(v) => formatTime(String(v))} stroke="var(--color-border)" tick={{ fill: 'var(--color-text-muted)', fontSize: 12 }} minTickGap={30} />
                  <YAxis width={36} stroke="var(--color-border)" tick={{ fill: 'var(--color-text-muted)', fontSize: 12 }} />
                  <Tooltip content={<ChartTooltip cores={cores} />} />
                  <Legend />
                  {cpuHosts.map((host, idx) => (
                    <Area
                      key={host}
                      type="monotone"
                      dataKey={host}
                      name={host}
                      stroke={CPU_COLORS[idx % CPU_COLORS.length]}
                      strokeWidth={2.5}
                      fill={`url(#${gradId('cpu', host)})`}
                      dot={false}
                      activeDot={{ r: 5, strokeWidth: 2, stroke: 'var(--color-bg-card)' }}
                    />
                  ))}
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card title={S.chartMemory}>
          {memSeries.length === 0 ? (
            <EmptyState title={S.emptyRange} />
          ) : (
            <div className={styles.chartWrap}>
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={memSeries}>
                  <defs>
                    {memHosts.map((host, idx) => (
                      <linearGradient
                        key={host}
                        id={gradId('mem', host)}
                        x1="0"
                        y1="0"
                        x2="0"
                        y2="1"
                      >
                        <stop
                          offset="0%"
                          stopColor={MEMORY_COLORS[idx % MEMORY_COLORS.length]}
                          stopOpacity={0.4}
                        />
                        <stop
                          offset="100%"
                          stopColor={MEMORY_COLORS[idx % MEMORY_COLORS.length]}
                          stopOpacity={0}
                        />
                      </linearGradient>
                    ))}
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" opacity={0.4} />
                  <XAxis dataKey="time" tickFormatter={(v) => formatTime(String(v))} stroke="var(--color-border)" tick={{ fill: 'var(--color-text-muted)', fontSize: 12 }} minTickGap={30} />
                  <YAxis width={36} stroke="var(--color-border)" tick={{ fill: 'var(--color-text-muted)', fontSize: 12 }} />
                  <Tooltip content={<ChartTooltip />} />
                  <Legend />
                  {memHosts.map((host, idx) => (
                    <Area
                      key={host}
                      type="monotone"
                      dataKey={host}
                      name={host}
                      stroke={MEMORY_COLORS[idx % MEMORY_COLORS.length]}
                      strokeWidth={2.5}
                      fill={`url(#${gradId('mem', host)})`}
                      dot={false}
                      activeDot={{ r: 5, strokeWidth: 2, stroke: 'var(--color-bg-card)' }}
                    />
                  ))}
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      <div className={styles.grid2}>
        <Card title={S.chartSeverity}>
          {severityData.length === 0 ? (
            <EmptyState title={S.emptyIncidents} />
          ) : (
            <div className={styles.chartWrap}>
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={severityData} dataKey="value" nameKey="name" innerRadius={60} outerRadius={95} paddingAngle={2}>
                    {severityData.map((d) => (
                      <Cell key={d.name} fill={SEVERITY_COLORS[d.name as Severity]} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={GLASS_TOOLTIP_STYLE} />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card title={S.chartEventsByType}>
          {eventsByType.length === 0 ? (
            <EmptyState title={S.emptyEvents} />
          ) : (
            <div className={styles.chartWrap}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={eventsByType}>
                  <defs>
                    <linearGradient id="grad-bar-events" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--color-accent)" stopOpacity={1} />
                      <stop offset="100%" stopColor="var(--color-accent)" stopOpacity={0.6} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" opacity={0.4} />
                  <XAxis dataKey="name" stroke="var(--color-border)" tick={{ fill: 'var(--color-text-muted)', fontSize: 10 }} interval={0} angle={-15} textAnchor="end" height={55} />
                  <YAxis width={36} stroke="var(--color-border)" tick={{ fill: 'var(--color-text-muted)', fontSize: 12 }} />
                  <Tooltip contentStyle={GLASS_TOOLTIP_STYLE} />
                  <Bar dataKey="value" fill="url(#grad-bar-events)" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      <Card title={S.chartTopIps}>
        {topIps.length === 0 ? (
          <EmptyState title={S.emptyEvents} />
        ) : (
          <div className={styles.chartWrap}>
            <ResponsiveContainer width="100%" height="100%">
                <BarChart data={topIps} layout="vertical" margin={{ left: 20, right: 20 }}>
                <defs>
                  <linearGradient id="grad-bar-ips" x1="0" y1="0" x2="1" y2="0">
                    <stop offset="0%" stopColor="var(--sev-high)" stopOpacity={0.6} />
                    <stop offset="100%" stopColor="var(--sev-high)" stopOpacity={1} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" opacity={0.4} />
                <XAxis type="number" stroke="var(--color-border)" tick={{ fill: 'var(--color-text-muted)', fontSize: 12 }} />
                <YAxis type="category" dataKey="ip" width={110} stroke="var(--color-border)" tick={{ fill: 'var(--color-text-muted)', fontSize: 12 }} />
                <Tooltip contentStyle={GLASS_TOOLTIP_STYLE} />
                <Bar dataKey="value" fill="url(#grad-bar-ips)" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      <Card title={S.recentIncidents}>
        {recentIncidents.length === 0 ? (
          <EmptyState title={S.emptyIncidents} />
        ) : (
          <DataTable
            columns={incidentColumns}
            data={recentIncidents}
            rowKey={(i) => i.id}
            pageSize={8}
            onRowClick={(i) => navigate(`/incidents/${i.id}`)}
          />
        )}
      </Card>

      <Toast message={toast} onClose={() => setToast('')} />
      {keyGate && (
        <ApiKeyGate
          onDone={() => setKeyGate(false)}
          onClose={() => setKeyGate(false)}
        />
      )}
    </div>
  )
}
