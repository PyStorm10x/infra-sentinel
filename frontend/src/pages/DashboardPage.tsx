import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { S } from '../i18n/strings'
import { formatDate, formatTime, rangeStart } from '../lib/format'
import type { TimeRange } from '../lib/format'
import { api, isDemoMode } from '../services/api'
import type { Anomaly, Incident, Metric, SecurityEvent, Severity } from '../services/api'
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

const HOSTS = ['web-01', 'db-01', 'backup-01']
const SEVERITIES: Severity[] = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
const SEVERITY_COLORS: Record<Severity, string> = {
  LOW: '#38bdf8',
  MEDIUM: '#f59e0b',
  HIGH: '#fb7185',
  CRITICAL: '#ef4444',
}

type ChartPoint = { time: string; [key: string]: string | number }

function buildSeries(metrics: Metric[]): ChartPoint[] {
  const map = new Map<string, ChartPoint>()
  for (const m of metrics) {
    const row = map.get(m.timestamp) ?? { time: m.timestamp }
    row[m.host] = m.value
    map.set(m.timestamp, row)
  }
  return [...map.values()].sort((a, b) => new Date(a.time).getTime() - new Date(b.time).getTime())
}

async function fetchMetricSeries(metricName: string, since: string): Promise<Metric[]> {
  const responses = await Promise.all(
    HOSTS.map((host) =>
      api.get<Metric[]>('/metrics', {
        params: { metric_name: metricName, host, since, limit: 5000 },
      }),
    ),
  )
  return responses.flatMap((r) => r.data)
}

export function DashboardPage() {
  const [range, setRange] = useState<TimeRange>('24h')
  const [toast, setToast] = useState('')
  const [keyGate, setKeyGate] = useState(false)
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const startIso = useMemo(() => rangeStart(range).toISOString(), [range])
  const start24h = useMemo(() => rangeStart('24h').toISOString(), [])

  const incidentsQ = useQuery({
    queryKey: ['incidents'],
    queryFn: async () => (await api.get<Incident[]>('/incidents', { params: { limit: 1000 } })).data,
    refetchInterval: 30000,
  })

  const cpuQ = useQuery({
    queryKey: ['dashboard-cpu', startIso],
    queryFn: () => fetchMetricSeries('cpu.percent', startIso),
    refetchInterval: 30000,
  })

  const memQ = useQuery({
    queryKey: ['dashboard-memory', startIso],
    queryFn: () => fetchMetricSeries('memory.percent', startIso),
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
  const kpiHosts = new Set((cpuQ.data ?? []).map((m) => m.host)).size

  const cpuSeries = useMemo(() => buildSeries(cpuQ.data ?? []), [cpuQ.data])
  const memSeries = useMemo(() => buildSeries(memQ.data ?? []), [memQ.data])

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
        <KpiCard label={S.kpiOpen} value={kpiOpen} />
        <KpiCard label={S.kpiCritical} value={kpiCritical} />
        <KpiCard label={S.kpiAnomalies} value={kpiAnomalies} />
        <KpiCard label={S.kpiHosts} value={kpiHosts} />
      </div>

      <div className={styles.grid2}>
        <Card title={S.chartCpu}>
          {cpuSeries.length === 0 ? (
            <EmptyState title={S.emptyRange} />
          ) : (
            <div className={styles.chartWrap}>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={cpuSeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="time" tickFormatter={(v) => formatTime(String(v))} tick={{ fill: 'var(--text-muted)', fontSize: 11 }} minTickGap={30} />
                  <YAxis tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                  <Tooltip labelFormatter={(v) => formatDate(String(v))} contentStyle={{ background: 'var(--bg-elev-2)', border: '1px solid var(--border)', borderRadius: 8 }} />
                  <Legend />
                  {HOSTS.map((host, idx) => (
                    <Line key={host} type="monotone" dataKey={host} stroke={['#4f8cff', '#22d3ee', '#f59e0b'][idx]} dot={false} strokeWidth={2} />
                  ))}
                </LineChart>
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
                <LineChart data={memSeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="time" tickFormatter={(v) => formatTime(String(v))} tick={{ fill: 'var(--text-muted)', fontSize: 11 }} minTickGap={30} />
                  <YAxis tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                  <Tooltip labelFormatter={(v) => formatDate(String(v))} contentStyle={{ background: 'var(--bg-elev-2)', border: '1px solid var(--border)', borderRadius: 8 }} />
                  <Legend />
                  {HOSTS.map((host, idx) => (
                    <Line key={host} type="monotone" dataKey={host} stroke={['#4f8cff', '#22d3ee', '#f59e0b'][idx]} dot={false} strokeWidth={2} />
                  ))}
                </LineChart>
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
                  <Tooltip contentStyle={{ background: 'var(--bg-elev-2)', border: '1px solid var(--border)', borderRadius: 8 }} />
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
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="name" tick={{ fill: 'var(--text-muted)', fontSize: 10 }} interval={0} angle={-15} textAnchor="end" height={55} />
                  <YAxis tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                  <Tooltip contentStyle={{ background: 'var(--bg-elev-2)', border: '1px solid var(--border)', borderRadius: 8 }} />
                  <Bar dataKey="value" fill="#4f8cff" radius={[4, 4, 0, 0]} />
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
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis type="number" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                <YAxis type="category" dataKey="ip" width={110} tick={{ fill: 'var(--text-muted)', fontSize: 11 }} />
                <Tooltip contentStyle={{ background: 'var(--bg-elev-2)', border: '1px solid var(--border)', borderRadius: 8 }} />
                <Bar dataKey="value" fill="#fb7185" radius={[0, 4, 4, 0]} />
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
