import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { S } from '../i18n/strings'
import { formatDate, formatTime, formatNumber, rangeStart } from '../lib/format'
import type { TimeRange } from '../lib/format'
import { api } from '../services/api'
import type { Metric } from '../services/api'
import {
  Card,
  CardSkeleton,
  DataTable,
  EmptyState,
  ErrorState,
  TimeRangePicker,
} from '../components/ui'
import type { Column } from '../components/ui'
import styles from '../styles/app.module.css'

const HOSTS = ['web-01', 'db-01', 'backup-01']
const METRIC_NAMES = [
  'cpu.percent',
  'memory.percent',
  'network.bytes_sent',
  'network.bytes_recv',
  'disk.usage_percent',
]
const COLORS = ['#4f8cff', '#22d3ee', '#f59e0b', '#fb7185', '#a78bfa', '#34d399']

type SeriesPoint = { time: string; [key: string]: string | number }

export function MetricsPage() {
  const [range, setRange] = useState<TimeRange>('24h')
  const [hosts, setHosts] = useState<string[]>(['web-01'])
  const [metrics, setMetrics] = useState<string[]>(['cpu.percent'])
  const startIso = useMemo(() => rangeStart(range).toISOString(), [range])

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

  const seriesKeys = useMemo(
    () => hosts.flatMap((h) => metrics.map((m) => ({ host: h, metric: m, key: `${h} · ${m}` }))),
    [hosts, metrics],
  )

  const chartData = useMemo(() => {
    const map = new Map<string, SeriesPoint>()
    for (const group of seriesQ.data ?? []) {
      for (const row of group.rows) {
        const point = map.get(row.timestamp) ?? { time: row.timestamp }
        point[`${group.host} · ${group.metric}`] = row.value
        map.set(row.timestamp, point)
      }
    }
    return [...map.values()].sort(
      (a, b) => new Date(a.time).getTime() - new Date(b.time).getTime(),
    )
  }, [seriesQ.data])

  const latestRows = useMemo(() => {
    const all = (seriesQ.data ?? []).flatMap((g) => g.rows)
    return [...all]
      .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime())
      .slice(0, 50)
  }, [seriesQ.data])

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

      {seriesQ.isLoading && <CardSkeleton height={260} />}
      {seriesQ.isError && <ErrorState onRetry={() => void seriesQ.refetch()} />}

      {!seriesQ.isLoading && !seriesQ.isError && (
        <>
          <Card title={S.pageMetrics}>
            {chartData.length === 0 ? (
              <EmptyState title={S.emptyRange} />
            ) : (
              <div className={styles.chartWrap} style={{ height: 320 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                    <XAxis dataKey="time" tickFormatter={(v) => formatTime(String(v))} tick={{ fill: 'var(--text-muted)', fontSize: 11 }} minTickGap={30} />
                    <YAxis tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                    <Tooltip labelFormatter={(v) => formatDate(String(v))} contentStyle={{ background: 'var(--bg-elev-2)', border: '1px solid var(--border)', borderRadius: 8 }} />
                    <Legend />
                    {seriesKeys.map((s, idx) => (
                      <Line
                        key={s.key}
                        type="monotone"
                        dataKey={s.key}
                        stroke={COLORS[idx % COLORS.length]}
                        dot={false}
                        strokeWidth={2}
                        connectNulls
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>

          <Card>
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
