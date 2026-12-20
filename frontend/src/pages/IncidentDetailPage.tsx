import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import {
  Area,
  AreaChart,
  CartesianGrid,
  ReferenceDot,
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
import { formatDate, formatTime, formatRelative } from '../lib/format'
import { api, fetchIncidentDetail } from '../services/api'
import type {
  Anomaly,
  IncidentComment,
  Metric,
  SecurityEvent,
} from '../services/api'
import {
  ApiKeyGate,
  Card,
  CardSkeleton,
  DataTable,
  EmptyState,
  ErrorState,
  SeverityBadge,
  StatusBadge,
  Toast,
} from '../components/ui'
import type { Column } from '../components/ui'
import styles from '../styles/app.module.css'

const MITRE_MAP: Record<string, { name: string; tactic: string }> = {
  T1110: { name: 'Brute Force', tactic: 'Credential Access' },
  T1078: { name: 'Valid Accounts', tactic: 'Initial Access' },
  T1059: { name: 'Command and Scripting Interpreter', tactic: 'Execution' },
  T1003: { name: 'OS Credential Dumping', tactic: 'Credential Access' },
  T1053: { name: 'Scheduled Task/Job', tactic: 'Persistence' },
  T1548: { name: 'Abuse Elevation Control Mechanism', tactic: 'Privilege Escalation' },
  T1070: { name: 'Indicator Removal', tactic: 'Defense Evasion' },
  T1499: { name: 'Endpoint Denial of Service', tactic: 'Impact' },
  T1048: { name: 'Exfiltration Over Alternative Protocol', tactic: 'Exfiltration' },
  T1543: { name: 'Create or Modify System Process', tactic: 'Persistence' },
}

export function IncidentDetailPage() {
  const { id } = useParams()
  const incidentId = Number(id)
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [toast, setToast] = useState('')
  const [keyGate, setKeyGate] = useState(false)
  const [commentText, setCommentText] = useState('')

  const detailQ = useQuery({
    queryKey: ['incident-detail', incidentId],
    queryFn: async () => (await fetchIncidentDetail(Number(incidentId))).data,
    enabled: Number.isFinite(incidentId),
  })

  const commentsQ = useQuery({
    queryKey: ['incident-comments', incidentId],
    queryFn: async () =>
      (await api.get<IncidentComment[]>(`/incidents/${incidentId}/comments`)).data,
    enabled: Number.isFinite(incidentId),
  })

  const anomaliesQ = useQuery({
    queryKey: ['anomalies'],
    queryFn: async () => (await api.get<Anomaly[]>('/anomalies', { params: { limit: 1000 } })).data,
  })

  const incident = detailQ.data
  const relatedEvents = useMemo(
    () => incident?.related_events ?? [],
    [incident?.related_events],
  )
  const eventsByIp = useMemo(() => {
    const groups = new Map<string, SecurityEvent[]>()
    for (const ev of relatedEvents) {
      const ip = ev.source_ip || 'unknown'
      if (!groups.has(ip)) groups.set(ip, [])
      groups.get(ip)!.push(ev)
    }
    return [...groups.entries()]
      .map(([ip, events]) => ({ ip, count: events.length, events }))
      .sort((a, b) => b.count - a.count)
  }, [relatedEvents])

  const anomaly = useMemo(
    () => (anomaliesQ.data ?? []).find((a) => a.id === incident?.anomaly_id),
    [anomaliesQ.data, incident?.anomaly_id],
  )

  const relatedMetricsQ = useQuery({
    queryKey: ['related-metrics', anomaly?.id],
    queryFn: async () => {
      if (!anomaly || !anomaly.metric_name) return []
      const center = new Date(anomaly.timestamp).getTime()
      const params: Record<string, string | number> = {
        metric_name: anomaly.metric_name,
        since: new Date(center - 30 * 60 * 1000).toISOString(),
        until: new Date(center + 30 * 60 * 1000).toISOString(),
        limit: 1000,
      }
      if (anomaly.host) params.host = anomaly.host
      return (await api.get<Metric[]>('/metrics', { params })).data
    },
    enabled: Boolean(anomaly?.metric_name),
  })

  useEffect(() => {
    if (!toast) return
    const timer = setTimeout(() => setToast(''), 3500)
    return () => clearTimeout(timer)
  }, [toast])

  const handleAuthError = (err: unknown) => {
    if (axios.isAxiosError(err) && err.response?.status === 401) setKeyGate(true)
  }

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ['incident-detail', incidentId] })
    void queryClient.invalidateQueries({ queryKey: ['incident-comments', incidentId] })
    void queryClient.invalidateQueries({ queryKey: ['incidents'] })
  }

  const acknowledge = useMutation({
    mutationFn: async () =>
      api.post(`/incidents/${incidentId}/acknowledge`, { acknowledged_by: 'web-ui' }),
    onSuccess: () => {
      setToast(S.toastAck)
      invalidateAll()
    },
    onError: handleAuthError,
  })

  const falsePositive = useMutation({
    mutationFn: async () =>
      api.post(`/incidents/${incidentId}/false-positive`, { acknowledged_by: 'web-ui' }),
    onSuccess: () => {
      setToast(S.toastFalsePositive)
      invalidateAll()
    },
    onError: handleAuthError,
  })

  const addComment = useMutation({
    mutationFn: async (text: string) =>
      api.post(`/incidents/${incidentId}/comments`, { author: 'web-ui', text }),
    onSuccess: () => {
      setCommentText('')
      setToast(S.toastComment)
      void queryClient.invalidateQueries({ queryKey: ['incident-comments', incidentId] })
    },
    onError: handleAuthError,
  })

  if (detailQ.isLoading) {
    return (
      <div className={styles.stack}>
        <CardSkeleton height={80} />
        <div className={styles.grid2}>
          <CardSkeleton height={180} />
          <CardSkeleton height={180} />
        </div>
      </div>
    )
  }

  if (detailQ.isError || !incident) {
    return <ErrorState onRetry={() => void detailQ.refetch()} />
  }

  const sortedMetrics = [...(relatedMetricsQ.data ?? [])].sort(
    (a, b) => new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime(),
  )

  const eventColumns: Column<SecurityEvent>[] = [
    { key: 'time', header: S.colTime, render: (e) => formatDate(e.timestamp), sortValue: (e) => e.timestamp },
    { key: 'type', header: S.colEventType, render: (e) => e.event_type },
    { key: 'severity', header: S.colSeverity, render: (e) => <SeverityBadge severity={e.severity} /> },
    { key: 'user', header: S.colUser, render: (e) => e.user ?? '—' },
  ]

  const mitre = incident.mitre_technique_id ? MITRE_MAP[incident.mitre_technique_id] : undefined
  const comments = commentsQ.data ?? []

  return (
    <div className={styles.stack}>
      <div className={styles.pageHeader}>
        <div>
          <div className={styles.dim}>
            <Link to="/incidents">{S.pageIncidents}</Link> / #{incident.id}
          </div>
          <h1 className={styles.pageTitle}>{incident.title}</h1>
          <div className={styles.row} style={{ marginTop: 8 }}>
            <SeverityBadge severity={incident.severity} />
            <StatusBadge status={incident.status} />
            <span className={styles.dim}>{formatDate(incident.timestamp)}</span>
            <span className={styles.dim}>({formatRelative(incident.timestamp)})</span>
          </div>
        </div>
        <div className={styles.pageActions}>
          {incident.status === 'OPEN' && (
            <>
              <button
                type="button"
                className={`${styles.button} ${styles.buttonPrimary}`}
                onClick={() => acknowledge.mutate()}
                disabled={acknowledge.isPending}
              >
                {S.btnAcknowledge}
              </button>
              <button
                type="button"
                className={`${styles.button} ${styles.buttonDanger}`}
                onClick={() => falsePositive.mutate()}
                disabled={falsePositive.isPending}
              >
                {S.btnFalsePositive}
              </button>
            </>
          )}
        </div>
      </div>

      <div className={styles.grid2}>
        <Card title={S.llmAnalysis}>
          <div className={styles.stack}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span aria-hidden="true" style={{ fontSize: 20 }}>
                🤖
              </span>
              <span style={{ fontWeight: 600 }}>{S.llmAnalysis}</span>
            </div>
            {incident.llm_fallback && (
              <span className={`${styles.badge} ${styles.badgeFallback}`}>
                {S.llmFallbackBadge}
              </span>
            )}
            <div>
              <div className={styles.filterLabel}>{S.explanation}</div>
              <div>{incident.explanation ?? incident.description ?? '—'}</div>
            </div>
            <div>
              <div className={styles.filterLabel}>{S.recommendedAction}</div>
              <div>{incident.recommended_action ?? '—'}</div>
            </div>
          </div>
        </Card>

        <Card title={S.mitreCard}>
          <div className={styles.stack}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span aria-hidden="true" style={{ fontSize: 20 }}>
                🎯
              </span>
              <span style={{ fontWeight: 600 }}>{S.mitreCard}</span>
            </div>
            <div>
              <div className={styles.filterLabel}>{S.technique}</div>
              <div>
                <strong>{incident.mitre_technique_id ?? '—'}</strong>{' '}
                {mitre?.name ? `— ${mitre.name}` : ''}
              </div>
            </div>
            <div>
              <div className={styles.filterLabel}>{S.tactic}</div>
              <div>{mitre?.tactic ?? '—'}</div>
            </div>
            {incident.mitre_technique_id && (
              <a
                href={`https://attack.mitre.org/wiki/Technique/${incident.mitre_technique_id}`}
                target="_blank"
                rel="noreferrer"
              >
                attack.mitre.org/wiki/Technique/{incident.mitre_technique_id}
              </a>
            )}
          </div>
        </Card>
      </div>

      <div className={styles.grid2}>
        <Card title={S.relatedMetrics}>
          {!anomaly || sortedMetrics.length === 0 ? (
            <EmptyState title={S.noRelatedMetrics} />
          ) : (
            <div className={styles.chartWrap}>
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={sortedMetrics}>
                  <defs>
                    <linearGradient id="grad-incident-metric" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--color-accent)" stopOpacity={0.4} />
                      <stop offset="100%" stopColor="var(--color-accent)" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" opacity={0.4} />
                  <XAxis dataKey="timestamp" tickFormatter={(v) => formatTime(String(v))} stroke="var(--color-border)" tick={{ fill: 'var(--color-text-muted)', fontSize: 11 }} minTickGap={30} />
                  <YAxis stroke="var(--color-border)" tick={{ fill: 'var(--color-text-muted)', fontSize: 11 }} />
                  <Tooltip labelFormatter={(v) => formatDate(String(v))} contentStyle={GLASS_TOOLTIP_STYLE} />
                  <Area type="monotone" dataKey="value" stroke="var(--color-accent)" fill="url(#grad-incident-metric)" dot={false} strokeWidth={2} />
                  {anomaly.value !== null && (
                    <ReferenceDot
                      x={anomaly.timestamp}
                      y={anomaly.value}
                      r={5}
                      fill="var(--fail)"
                      stroke="var(--fail)"
                    />
                  )}
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card title={`${S.relatedEvents} (${relatedEvents.length})`}>
          {relatedEvents.length === 0 ? (
            <EmptyState title={S.noRelatedEvents} />
          ) : (
            <div className={styles.eventsByIp}>
              {eventsByIp.map(({ ip, count, events }) => (
                <div key={ip} className={styles.ipGroup}>
                  <div className={styles.ipGroupHeader}>
                    <span className={styles.mono}>{ip}</span>
                    <span className={styles.badge}>{count} событий</span>
                  </div>
                  <DataTable
                    columns={eventColumns}
                    data={events}
                    rowKey={(e) => e.id}
                    pageSize={5}
                    emptyTitle={S.noEvents}
                  />
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>

      <div className={styles.grid2}>
        <Card title={S.timeline}>
          <div className={styles.timeline}>
            <div className={styles.timelineItem}>
              <strong>{S.created}</strong> — {formatDate(incident.timestamp)}
            </div>
            {incident.acknowledged_at && (
              <div className={styles.timelineItem}>
                <strong>{incident.status === 'FALSE_POSITIVE' ? S.falsePositive : S.acknowledged}</strong>{' '}
                — {formatDate(incident.acknowledged_at)}
                {incident.acknowledged_by ? ` (${incident.acknowledged_by})` : ''}
              </div>
            )}
            {comments.map((c) => (
              <div key={c.id} className={styles.timelineItem}>
                <strong>{c.author}</strong> — {formatDate(c.created_at)}
                <div>{c.text}</div>
              </div>
            ))}
            {incident.status === 'FALSE_POSITIVE' && !incident.acknowledged_at && (
              <div className={styles.timelineItem}>
                <strong>{S.falsePositive}</strong>
              </div>
            )}
          </div>
        </Card>

        <Card title={S.comments}>
          <div className={styles.stack}>
            {comments.length === 0 && <div className={styles.dim}>{S.noComments}</div>}
            {comments.map((c) => (
              <div key={c.id} className={styles.card} style={{ boxShadow: 'none', padding: 10 }}>
                <div className={styles.row} style={{ justifyContent: 'space-between' }}>
                  <strong>{c.author}</strong>
                  <span className={styles.dim}>{formatDate(c.created_at)}</span>
                </div>
                <div style={{ marginTop: 6 }}>{c.text}</div>
              </div>
            ))}
            <textarea
              className={styles.textarea}
              placeholder={S.commentPlaceholder}
              value={commentText}
              onChange={(e) => setCommentText(e.target.value)}
            />
            <button
              type="button"
              className={`${styles.button} ${styles.buttonPrimary}`}
              onClick={() => commentText.trim() && addComment.mutate(commentText.trim())}
              disabled={addComment.isPending || !commentText.trim()}
            >
              {S.btnAddComment}
            </button>
          </div>
        </Card>
      </div>

      <Toast message={toast} onClose={() => setToast('')} />
      {keyGate && (
        <ApiKeyGate
          onDone={() => {
            setKeyGate(false)
            invalidateAll()
          }}
          onClose={() => setKeyGate(false)}
        />
      )}
      <button type="button" className={styles.button} onClick={() => navigate('/incidents')}>
        {S.prev}
      </button>
    </div>
  )
}
