import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { S } from '../i18n/strings'
import { formatDate } from '../lib/format'
import { api, API_BASE, askAiIncident, isDemoMode } from '../services/api'
import type {
  Incident,
  IncidentAiResponse,
  SemanticSearchResponse,
  Severity,
} from '../services/api'
import { useIncidentStream } from '../hooks/useIncidentStream'
import {
  ApiKeyGate,
  Card,
  DataTable,
  EmptyState,
  ErrorState,
  SeverityBadge,
  StatusBadge,
  Toast,
} from '../components/ui'
import type { Column } from '../components/ui'
import styles from '../styles/app.module.css'

const SEVERITIES: Severity[] = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
const STATUSES = ['OPEN', 'ACKNOWLEDGED', 'FALSE_POSITIVE'] as const

export function IncidentsPage() {
  const [params, setParams] = useSearchParams()
  const [selected, setSelected] = useState<Set<string | number>>(new Set())
  const [toast, setToast] = useState('')
  const [keyGate, setKeyGate] = useState(false)
  const [semanticQuery, setSemanticQuery] = useState('')
  const [semanticResult, setSemanticResult] = useState<SemanticSearchResponse | null>(null)
  const [aiIncident, setAiIncident] = useState<Incident | null>(null)
  const [aiResult, setAiResult] = useState<IncidentAiResponse | null>(null)
  const [aiLoading, setAiLoading] = useState(false)
  const [aiError, setAiError] = useState('')
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const severities = params.getAll('severity')
  const statuses = params.getAll('status')
  const host = params.get('host') ?? ''
  const llm = params.get('llm') ?? 'any'
  const q = params.get('q') ?? ''
  const tab = params.get('tab') === 'semantic' ? 'semantic' : 'list'

  const updateParams = (mutate: (next: URLSearchParams) => void) => {
    const next = new URLSearchParams(params)
    mutate(next)
    setParams(next, { replace: true })
  }

  const toggleMulti = (key: string, value: string) => {
    updateParams((next) => {
      const current = next.getAll(key)
      next.delete(key)
      const updated = current.includes(value)
        ? current.filter((v) => v !== value)
        : [...current, value]
      updated.forEach((v) => next.append(key, v))
    })
  }

  const incidentsQ = useQuery({
    queryKey: ['incidents'],
    queryFn: async () => (await api.get<Incident[]>('/incidents', { params: { limit: 1000 } })).data,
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

  const handleAuthError = (err: unknown) => {
    if (axios.isAxiosError(err) && err.response?.status === 401) setKeyGate(true)
  }

  const simulate = useMutation({
    mutationFn: async () => api.post('/incidents/simulate', {}),
    onSuccess: () => {
      setToast(S.toastSimulated)
      void queryClient.invalidateQueries({ queryKey: ['incidents'] })
    },
    onError: handleAuthError,
  })

  const bulkAck = useMutation({
    mutationFn: async (ids: number[]) =>
      api.post('/incidents/bulk-acknowledge', { ids, acknowledged_by: 'web-ui' }),
    onSuccess: () => {
      setToast(S.toastBulk)
      setSelected(new Set())
      void queryClient.invalidateQueries({ queryKey: ['incidents'] })
    },
    onError: handleAuthError,
  })

  const semanticSearch = useMutation({
    mutationFn: async (query: string) =>
      (await api.post<SemanticSearchResponse>('/incidents/search', { q: query })).data,
    onSuccess: (data) => setSemanticResult(data),
  })

  // Детальный AI-разбор строки: LLM вызывается только по нажатию кнопки.
  const runIncidentAi = async (incident: Incident) => {
    setAiLoading(true)
    setAiError('')
    try {
      setAiResult(await askAiIncident(incident.id))
    } catch {
      setAiError(S.aiError)
    } finally {
      setAiLoading(false)
    }
  }

  const openIncidentAi = (incident: Incident) => {
    setAiIncident(incident)
    setAiResult(null)
    setAiError('')
    void runIncidentAi(incident)
  }

  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase()
    return (incidentsQ.data ?? []).filter((inc) => {
      if (severities.length > 0 && !severities.includes(inc.severity)) return false
      if (statuses.length > 0 && !statuses.includes(inc.status)) return false
      if (host && !(inc.host ?? '').toLowerCase().includes(host.toLowerCase())) return false
      if (llm === 'true' && !inc.llm_fallback) return false
      if (llm === 'false' && inc.llm_fallback) return false
      if (needle) {
        const text = `${inc.title} ${inc.description ?? ''}`.toLowerCase()
        if (!text.includes(needle)) return false
      }
      return true
    })
  }, [incidentsQ.data, severities, statuses, host, llm, q])

  const exportUrl = useMemo(() => {
    const p = new URLSearchParams()
    severities.forEach((s) => p.append('severity', s))
    statuses.forEach((s) => p.append('status', s))
    if (host) p.set('host', host)
    if (llm !== 'any') p.set('llm_fallback', llm)
    if (q) p.set('q', q)
    const qs = p.toString()
    return `${API_BASE}/incidents/export.csv${qs ? `?${qs}` : ''}`
  }, [severities, statuses, host, llm, q])

  const columns: Column<Incident>[] = [
    { key: 'id', header: S.colId, render: (i) => <span className={styles.mono}>#{i.id}</span>, sortValue: (i) => i.id },
    { key: 'time', header: S.colTime, render: (i) => formatDate(i.timestamp), sortValue: (i) => i.timestamp },
    { key: 'title', header: S.colTitle, render: (i) => i.title },
    { key: 'severity', header: S.colSeverity, render: (i) => <SeverityBadge severity={i.severity} />, sortValue: (i) => i.severity },
    { key: 'status', header: S.colStatus, render: (i) => <StatusBadge status={i.status} />, sortValue: (i) => i.status },
    { key: 'mitre', header: S.colMitre, render: (i) => i.mitre_technique_id ?? '—' },
    {
      key: 'llm',
      header: S.colLlm,
      render: (i) =>
        i.llm_fallback ? (
          <span title={S.llmFallbackBadge} style={{ color: 'var(--warn)' }}>
            ⚠
          </span>
        ) : (
          <span title="LLM" style={{ color: 'var(--ok)' }}>
            ✓
          </span>
        ),
      sortValue: (i) => (i.llm_fallback ? 1 : 0),
    },
    {
      key: 'actions',
      header: S.colActions,
      render: (i) =>
        i.status === 'OPEN' ? (
          <button
            type="button"
            className={styles.button}
            onClick={(e) => {
              e.stopPropagation()
              void api
                .post(`/incidents/${i.id}/acknowledge`, { acknowledged_by: 'web-ui' })
                .then(() => {
                  setToast(S.toastAck)
                  return queryClient.invalidateQueries({ queryKey: ['incidents'] })
                })
                .catch(handleAuthError)
            }}
          >
            {S.btnAcknowledge}
          </button>
        ) : (
          <span className={styles.dim}>—</span>
        ),
    },
    {
      key: 'ai',
      header: S.colAi,
      render: (i) => (
        <button
          type="button"
          className={`${styles.button} ${styles.aiRowButton}`}
          onClick={(e) => {
            e.stopPropagation()
            openIncidentAi(i)
          }}
          title={S.aiIncidentHint}
        >
          {S.aiAskIncident}
        </button>
      ),
    },
  ]

  const semanticColumns: Column<Incident>[] = [
    { key: 'id', header: S.colId, render: (i) => <span className={styles.mono}>#{i.id}</span>, sortValue: (i) => i.id },
    { key: 'title', header: S.colTitle, render: (i) => i.title },
    { key: 'severity', header: S.colSeverity, render: (i) => <SeverityBadge severity={i.severity} /> },
    { key: 'status', header: S.colStatus, render: (i) => <StatusBadge status={i.status} /> },
    { key: 'mitre', header: S.colMitre, render: (i) => i.mitre_technique_id ?? '—' },
  ]

  if (incidentsQ.isLoading) {
    return (
      <div className={styles.stack}>
        <div className={styles.pageHeader}>
          <h1 className={styles.pageTitle}>{S.pageIncidents}</h1>
        </div>
        <Card>
          <div className={styles.skeleton} style={{ height: 240 }} />
        </Card>
      </div>
    )
  }

  if (incidentsQ.isError) {
    return <ErrorState onRetry={() => void incidentsQ.refetch()} />
  }

  const selectedIds = [...selected].map((v) => Number(v)).filter((n) => Number.isFinite(n))

  return (
    <div className={styles.stack}>
      <div className={styles.pageHeader}>
        <h1 className={styles.pageTitle}>{S.pageIncidents}</h1>
        <div className={styles.pageActions}>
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
          <a className={styles.button} href={exportUrl} download="incidents.csv">
            {S.btnExportCsv}
          </a>
          <button
            type="button"
            className={styles.button}
            onClick={() => void incidentsQ.refetch()}
          >
            {S.btnRefresh}
          </button>
        </div>
      </div>

      <div className={styles.tabs}>
        <button
          type="button"
          className={`${styles.tab} ${tab === 'list' ? styles.tabActive : ''}`}
          onClick={() => updateParams((n) => n.delete('tab'))}
        >
          {S.pageIncidents}
        </button>
        <button
          type="button"
          className={`${styles.tab} ${tab === 'semantic' ? styles.tabActive : ''}`}
          onClick={() => updateParams((n) => n.set('tab', 'semantic'))}
        >
          {S.btnSemanticSearch}
        </button>
      </div>

      {tab === 'semantic' ? (
        <Card>
          <div className={styles.toolbar}>
            <input
              className={styles.input}
              style={{ flex: 1, minWidth: 220 }}
              placeholder={S.semanticSearchPlaceholder}
              value={semanticQuery}
              onChange={(e) => setSemanticQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && semanticQuery.trim()) {
                  semanticSearch.mutate(semanticQuery.trim())
                }
              }}
            />
            <button
              type="button"
              className={`${styles.button} ${styles.buttonPrimary}`}
              onClick={() => semanticQuery.trim() && semanticSearch.mutate(semanticQuery.trim())}
              disabled={semanticSearch.isPending || !semanticQuery.trim()}
            >
              {S.btnSemanticSearch}
            </button>
          </div>
          <div style={{ marginTop: 14 }} className={styles.stack}>
            {semanticSearch.isError && (
              <ErrorState
                message={semanticSearch.error instanceof Error ? semanticSearch.error.message : undefined}
                onRetry={() => semanticQuery.trim() && semanticSearch.mutate(semanticQuery.trim())}
              />
            )}
            {!semanticResult && !semanticSearch.isPending && !semanticSearch.isError && (
              <EmptyState title={S.semanticSearchEmpty} />
            )}
            {semanticResult && (
              <>
                {semanticResult.answer && (
                  <div className={styles.answerCard}>{semanticResult.answer}</div>
                )}
                {semanticResult.results.length === 0 ? (
                  <EmptyState title={S.emptyIncidents} />
                ) : (
                  <DataTable
                    columns={semanticColumns}
                    data={semanticResult.results}
                    rowKey={(i) => i.id}
                    onRowClick={(i) => navigate(`/incidents/${i.id}`)}
                  />
                )}
              </>
            )}
          </div>
        </Card>
      ) : (
        <>
          <div className={`${styles.filterBar} ${styles.animateIn}`}>
            <div className={styles.filterField}>
              <span className={styles.filterLabel}>{S.filterSeverity}</span>
              <div className={styles.chipGroup}>
                {SEVERITIES.map((sev) => (
                  <button
                    key={sev}
                    type="button"
                    className={`${styles.chip} ${severities.includes(sev) ? styles.chipActive : ''}`}
                    onClick={() => toggleMulti('severity', sev)}
                  >
                    {sev}
                  </button>
                ))}
              </div>
            </div>
            <div className={styles.filterField}>
              <span className={styles.filterLabel}>{S.filterStatus}</span>
              <div className={styles.chipGroup}>
                {STATUSES.map((st) => (
                  <button
                    key={st}
                    type="button"
                    className={`${styles.chip} ${statuses.includes(st) ? styles.chipActive : ''}`}
                    onClick={() => toggleMulti('status', st)}
                  >
                    {st}
                  </button>
                ))}
              </div>
            </div>
            <div className={styles.filterField}>
              <span className={styles.filterLabel}>{S.filterHost}</span>
              <input
                className={styles.input}
                value={host}
                onChange={(e) =>
                  updateParams((n) => {
                    if (e.target.value) n.set('host', e.target.value)
                    else n.delete('host')
                  })
                }
                placeholder="infrasentineldev"
              />
            </div>
            <div className={styles.filterField}>
              <span className={styles.filterLabel}>{S.filterLlm}</span>
              <select
                className={styles.select}
                value={llm}
                onChange={(e) =>
                  updateParams((n) => {
                    if (e.target.value === 'any') n.delete('llm')
                    else n.set('llm', e.target.value)
                  })
                }
              >
                <option value="any">{S.filterAny}</option>
                <option value="true">{S.filterTrue}</option>
                <option value="false">{S.filterFalse}</option>
              </select>
            </div>
            <div className={styles.filterField} style={{ flex: 1, minWidth: 220 }}>
              <span className={styles.filterLabel}>{S.filterSearch}</span>
              <input
                className={styles.input}
                value={q}
                onChange={(e) =>
                  updateParams((n) => {
                    if (e.target.value) n.set('q', e.target.value)
                    else n.delete('q')
                  })
                }
                placeholder={S.btnSearch}
              />
            </div>
          </div>

          <Card>
            <div className={styles.row} style={{ justifyContent: 'space-between', marginBottom: 10 }}>
              <div className={styles.row}>
                <button
                  type="button"
                  className={styles.button}
                  onClick={() => setSelected(new Set(filtered.map((i) => i.id)))}
                >
                  {S.btnSelectAll}
                </button>
                <button
                  type="button"
                  className={styles.button}
                  onClick={() => setSelected(new Set())}
                >
                  {S.btnClearSelection}
                </button>
              </div>
              {selected.size > 0 && (
                <button
                  type="button"
                  className={`${styles.button} ${styles.buttonPrimary}`}
                  onClick={() => bulkAck.mutate(selectedIds)}
                  disabled={bulkAck.isPending || selectedIds.length === 0}
                >
                  {S.btnBulkAck} ({selectedIds.length})
                </button>
              )}
            </div>
            <DataTable
              columns={columns}
              data={filtered}
              rowKey={(i) => i.id}
              pageSize={10}
              onRowClick={(i) => navigate(`/incidents/${i.id}`)}
              selectable
              selectedKeys={selected}
              onSelectionChange={setSelected}
              emptyTitle={S.emptyIncidents}
              emptyHint={S.emptyHint}
            />
          </Card>
        </>
      )}

      {aiIncident && (
        <div className={styles.modalBackdrop} onClick={() => setAiIncident(null)}>
          <div
            className={styles.modal}
            onClick={(e) => e.stopPropagation()}
            style={{ maxWidth: 640, maxHeight: '85vh', overflowY: 'auto' }}
            role="dialog"
            aria-modal="true"
            aria-label={S.aiIncidentTitle}
          >
            <h2 style={{ marginTop: 0, fontSize: 18 }}>{S.aiIncidentTitle}</h2>
            <div className={styles.dim} style={{ marginTop: -6, marginBottom: 12 }}>
              #{aiIncident.id} · {aiIncident.title}
            </div>
            <div className={styles.aiCard}>
              <div className={styles.aiHeaderText}>
                <span className={styles.aiBadge}>AI · GigaChat-2</span>
                <span className={styles.aiHint}>{S.aiIncidentHint}</span>
              </div>
              {aiLoading && (
                <div className={styles.aiLoading}>
                  <span className={styles.aiSpinner} aria-hidden="true" />
                  {S.aiThinking}
                </div>
              )}
              {!aiLoading && aiError && <div className={styles.aiError}>{aiError}</div>}
              {!aiLoading && aiResult && (
                <div className={styles.aiResult}>
                  <div className={styles.aiAnswer}>{aiResult.answer}</div>
                  <div className={styles.aiMeta}>
                    <span>
                      {S.aiGenerated}: {formatDate(aiResult.generated_at)}
                    </span>
                    <span>·</span>
                    <span>{aiResult.model}</span>
                    {aiResult.sources.length > 0 && (
                      <>
                        <span>·</span>
                        <span>
                          {S.aiSources}: {aiResult.sources.join(', ')}
                        </span>
                      </>
                    )}
                  </div>
                </div>
              )}
            </div>
            <div
              style={{
                display: 'flex',
                justifyContent: 'flex-end',
                gap: 8,
                marginTop: 16,
              }}
            >
              {aiError && !aiLoading && (
                <button
                  type="button"
                  className={styles.button}
                  onClick={() => void runIncidentAi(aiIncident)}
                >
                  {S.btnRetry}
                </button>
              )}
              <button
                type="button"
                className={`${styles.button} ${styles.buttonPrimary}`}
                onClick={() => setAiIncident(null)}
              >
                {S.componentClose}
              </button>
            </div>
          </div>
        </div>
      )}

      <Toast message={toast} onClose={() => setToast('')} />
      {keyGate && (
        <ApiKeyGate
          onDone={() => {
            setKeyGate(false)
            void queryClient.invalidateQueries({ queryKey: ['incidents'] })
          }}
          onClose={() => setKeyGate(false)}
        />
      )}
    </div>
  )
}
