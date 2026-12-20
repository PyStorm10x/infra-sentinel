import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { S } from '../i18n/strings'
import { formatDate, formatTime, formatNumber, rangeStart } from '../lib/format'
import type { TimeRange } from '../lib/format'
import { api, fetchMetricsAggregate } from '../services/api'
import type { Metric } from '../services/api'
import {
  AiInsightCard,
  Card,
  CardSkeleton,
  DataTable,
  EmptyState,
  ErrorState,
  KpiCard,
  TimeRangePicker,
} from '../components/ui'
import type { Column } from '../components/ui'
import styles from '../styles/app.module.css'

const HOSTS = ['infrasentineldev']
const METRIC_NAMES = [
  'cpu.percent',
  'memory.percent',
  'network.bytes_sent',
  'network.bytes_recv',
  'disk.usage_percent',
]
const COLORS = [
  'var(--color-cpu)',
  'var(--color-memory)',
  'var(--color-network)',
  'var(--color-disk)',
  'var(--color-accent)',
  'var(--sev-high)',
]
const HOURS_BY_RANGE: Record<TimeRange, number> = {
  '1h': 1,
  '6h': 6,
  '24h': 24,
  '7d': 168,
}

type SeriesPoint = { time: string; [key: string]: string | number }

// Безопасный id для SVG-градиента: ключ серии содержит хост и имя метрики
// с точками, которые нельзя оставлять в url(#...).
const seriesGradId = (key: string) => `grad-metric-${key.replace(/[^a-zA-Z0-9_-]/g, '-')}`

const GLASS_TOOLTIP_STYLE = {
  background: 'var(--color-bg-card-elev)',
  border: '1px solid var(--glass-border)',
  borderRadius: 12,
  backdropFilter: 'var(--glass-blur)',
  boxShadow: 'var(--shadow-lg)',
}

// Сетевые метрики могут быть в миллионах байт — сокращаем до КБ/МБ/ГБ,
// чтобы значение помещалось в KPI-карточку.
const formatMetricValue = (metric: string, value: number | null): string => {
  if (value === null) return '—'
  if (metric.startsWith('network.') && Math.abs(value) >= 1024) {
    const units = ['КБ', 'МБ', 'ГБ', 'ТБ']
    let v = value
    let idx = -1
    do {
      v /= 1024
      idx += 1
    } while (Math.abs(v) >= 1024 && idx < units.length - 1)
    return `${formatNumber(v)} ${units[idx]}`
  }
  return formatNumber(value)
}

export function MetricsPage() {
  const [range, setRange] = useState<TimeRange>('24h')
  const [hosts, setHosts] = useState<string[]>(['infrasentineldev'])
  const [metrics, setMetrics] = useState<string[]>(['cpu.percent'])
  const startIso = useMemo(() => rangeStart(range).toISOString(), [range])
  const hours = HOURS_BY_RANGE[range]

  const toggle = (list: string[], value: string, setter: (v: string[]) => void) => {
    if (list.includes(value)) {
      if (list.length > 1) setter(list.filter((v) => v !== value))
    } else {
      setter([...list, value])
    }
  }

  const seriesQ = useQuery({
    queryKey: ['metrics-series', startIso, hosts, metrics],
    queryFn: async () => {
      const requests: Promise<{ host: string; metric: string; rows: Metric[] }>[] = []
      for (const host of hosts) {
        for (const metric of metrics) {
          requests.push(
            api
              .get<Metric[]>('/metrics', {
                params: { metric_name: metric, host, since: startIso, limit: 5000 },
              })
              .then((r) => ({ host, metric, rows: r.data })),
          )
        }
      }
      return Promise.all(requests)
    },
    refetchInterval: 30000,
  })

  const aggQ = useQuery({
    queryKey: ['metrics-aggregate', hours, hosts, metrics],
    queryFn: async () => {
      const results = await Promise.all(
        metrics.map(async (metric) => {
          const response = await fetchMetricsAggregate({
            metric_name: metric,
            hours,
            hosts: hosts.join(','),
          })
          return { metric, points: response.data }
        }),
      )
      return results
    },
    refetchInterval: 30000,
  })

  const seriesKeys = useMemo(
    () => hosts.flatMap((h) => metrics.map((m) => ({ host: h, metric: m, key: `${h} · ${m}` }))),
    [hosts, metrics],
  )

  const chartData = useMemo(() => {
    const map = new Map<string, SeriesPoint>()
    for (const group of aggQ.data ?? []) {
      for (const point of group.points) {
        const row = map.get(point.bucket) ?? { time: point.bucket }
        row[`${point.host} · ${group.metric}`] = point.value
        map.set(point.bucket, row)
      }
    }
    return [...map.values()].sort((a, b) => String(a.time).localeCompare(String(b.time)))
  }, [aggQ.data])

  const latestRows = useMemo(() => {
    const all = (seriesQ.data ?? []).flatMap((g) => g.rows)
    return [...all]
      .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime())
      .slice(0, 50)
  }, [seriesQ.data])

  const metricKpis = useMemo(() => {
    const agg = aggQ.data ?? []
    const rows = seriesQ.data ?? []
    return metrics.map((metric) => {
      const values = agg
        .filter((g) => g.metric === metric)
        .flatMap((g) => g.points)
        .map((p) => p.value)
      const avg = values.length ? values.reduce((a, b) => a + b, 0) / values.length : null
      const max = values.length ? Math.max(...values) : null
      const latest = rows
        .flatMap((g) =>
          g.rows.filter((r) => r.metric_name === metric && hosts.includes(r.host)),
        )
        .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime())[0]
      return { metric, latest: latest?.value ?? null, avg, max }
    })
  }, [aggQ.data, seriesQ.data, metrics, hosts])

  const columns: Column<Metric>[] = [
    { key: 'time', header: S.colTime, render: (m) => formatDate(m.timestamp), sortValue: (m) => m.timestamp },
    { key: 'host', header: S.colHost, render: (m) => m.host, sortValue: (m) => m.host },
    { key: 'metric', header: S.colMetric, render: (m) => <span className={styles.mono}>{m.metric_name}</span>, sortValue: (m) => m.metric_name },
    { key: 'value', header: S.colValue, render: (m) => formatNumber(m.value), sortValue: (m) => m.value },
  ]

  return (
    <div className={styles.stack}>
      <div className={styles.pageHeader}>
        <h1 className={styles.pageTitle}>{S.pageMetrics}</h1>
        <TimeRangePicker value={range} onChange={setRange} />
      </div>

      <div className={styles.filterBar}>
        <div className={styles.filterField} style={{ minWidth: 240 }}>
          <span className={styles.filterLabel}>{S.metricsHost}</span>
          <div className={styles.chipGroup}>
            {HOSTS.map((h) => (
              <button
                key={h}
                type="button"
                className={`${styles.chip} ${hosts.includes(h) ? styles.chipActive : ''}`}
                onClick={() => toggle(hosts, h, setHosts)}
              >
                {h}
              </button>
            ))}
          </div>
        </div>
        <div className={styles.filterField} style={{ flex: 1 }}>
          <span className={styles.filterLabel}>{S.metricsMetric}</span>
          <div className={styles.chipGroup}>
            {METRIC_NAMES.map((m) => (
              <button
                key={m}
                type="button"
                className={`${styles.chip} ${metrics.includes(m) ? styles.chipActive : ''}`}
                onClick={() => toggle(metrics, m, setMetrics)}
              >
                {m}
              </button>
            ))}
          </div>
        </div>
      </div>

      {(seriesQ.isLoading || aggQ.isLoading) && <CardSkeleton height={260} />}
      {(seriesQ.isError || aggQ.isError) && (
        <ErrorState
          onRetry={() => {
            void seriesQ.refetch()
            void aggQ.refetch()
          }}
        />
      )}

      {!seriesQ.isLoading && !seriesQ.isError && !aggQ.isLoading && !aggQ.isError && (
        <>
          <div className={styles.kpiGrid}>
            {metricKpis.map((k, i) => (
              <div
                key={k.metric}
                className={`${styles.kpiCell} ${styles.animateIn}`}
                style={{ animationDelay: `${i * 70}ms` }}
              >
                <KpiCard
                  label={k.metric}
                  value={formatMetricValue(k.metric, k.latest)}
                  accent={COLORS[i % COLORS.length]}
                  hint={
                    k.avg === null
                      ? undefined
                      : `${S.metricsAvgShort} ${formatMetricValue(k.metric, k.avg)} · ${S.metricsMaxShort} ${formatMetricValue(k.metric, k.max)}`
                  }
                />
              </div>
            ))}
          </div>

          <AiInsightCard
            scope="metrics"
            hours={hours}
            title={S.aiMetricsTitle}
            hint={S.aiMetricsHint}
          />

          <Card title={S.pageMetrics}>
            {chartData.length === 0 ? (
              <EmptyState title={S.emptyRange} />
            ) : (
              <div className={styles.chartWrap} style={{ height: 320 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={chartData}>
                    {/* Recharts v3 не экспортирует Defs/LinearGradient — нативные SVG-элементы. */}
                    <defs>
                      {seriesKeys.map((s, idx) => (
                        <linearGradient
                          key={s.key}
                          id={seriesGradId(s.key)}
                          x1="0"
                          y1="0"
                          x2="0"
                          y2="1"
                        >
                          <stop
                            offset="0%"
                            stopColor={COLORS[idx % COLORS.length]}
                            stopOpacity={0.35}
                          />
                          <stop
                            offset="100%"
                            stopColor={COLORS[idx % COLORS.length]}
                            stopOpacity={0}
                          />
                        </linearGradient>
                      ))}
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" opacity={0.4} />
                    <XAxis dataKey="time" tickFormatter={(v) => formatTime(String(v))} stroke="var(--color-border)" tick={{ fill: 'var(--color-text-muted)', fontSize: 12 }} minTickGap={30} />
                    <YAxis width={36} stroke="var(--color-border)" tick={{ fill: 'var(--color-text-muted)', fontSize: 12 }} />
                    <Tooltip labelFormatter={(v) => formatDate(String(v))} contentStyle={GLASS_TOOLTIP_STYLE} />
                    <Legend />
                    {seriesKeys.map((s, idx) => (
                      <Area
                        key={s.key}
                        type="monotone"
                        dataKey={s.key}
                        name={s.key}
                        stroke={COLORS[idx % COLORS.length]}
                        fill={`url(#${seriesGradId(s.key)})`}
                        dot={false}
                        strokeWidth={2.5}
                        activeDot={{ r: 5, strokeWidth: 2, stroke: 'var(--color-bg-card)' }}
                        connectNulls
                      />
                    ))}
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>

          <Card title={S.metricsTableTitle}>
            {latestRows.length === 0 ? (
              <EmptyState title={S.noMetrics} />
            ) : (
              <DataTable
                columns={columns}
                data={latestRows}
                rowKey={(m) => m.id}
                pageSize={10}
                emptyTitle={S.noMetrics}
              />
            )}
          </Card>
        </>
      )}
    </div>
  )
}
