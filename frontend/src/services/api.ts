import axios from 'axios'

export const API_BASE = '/api/v1'

export const api = axios.create({
  baseURL: API_BASE,
  timeout: 15000,
})

api.interceptors.request.use((config) => {
  const key = localStorage.getItem('admin_api_key')
  if (key) config.headers.set('X-API-Key', key)
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('admin_api_key')
      window.dispatchEvent(new Event('api-key-cleared'))
    }
    return Promise.reject(error)
  },
)

export type Severity = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
export type IncidentStatus = 'OPEN' | 'ACKNOWLEDGED' | 'FALSE_POSITIVE'

export interface Metric {
  id: number
  timestamp: string
  metric_name: string
  value: number
  host: string
  labels: Record<string, unknown>
}

export type AggregatePoint = {
  bucket: string
  host: string
  value: number
  max: number
  min: number
}

export const fetchMetricsAggregate = (params: {
  metric_name: string
  hours: number
  source?: 'demo' | 'collector'
  hosts?: string
}) => api.get<AggregatePoint[]>('/metrics/aggregate', { params })

export interface SecurityEvent {
  id: number
  timestamp: string
  source_ip: string | null
  event_type: string
  user: string | null
  raw_log: string
  severity: Severity | string
  host: string
}

export interface Anomaly {
  id: number
  timestamp: string
  metric_id: number | null
  metric_name: string | null
  value: number | null
  expected_value: number | null
  score: number
  host: string
  description: string | null
}

export interface Incident {
  id: number
  timestamp: string
  title: string
  description: string | null
  incident_type: string | null
  severity: Severity
  mitre_technique_id: string | null
  recommended_action: string | null
  explanation: string | null
  status: IncidentStatus
  acknowledged_at: string | null
  acknowledged_by: string | null
  llm_fallback: boolean
  host?: string | null
  raw_event_ids: number[]
  raw_event_id?: number | null
  anomaly_id?: number | null
}

export interface IncidentDetail extends Incident {
  related_events: SecurityEvent[]
}

export const fetchIncidentDetail = (id: number) =>
  api.get<IncidentDetail>(`/incidents/${id}`)

export interface IncidentComment {
  id: number
  incident_id: number
  author: string
  text: string
  created_at: string
}

export interface StatusResponse {
  db: 'ok' | 'fail'
  redis: 'ok' | 'fail'
  chroma: 'ok' | 'fail'
  llm: 'ok' | 'degraded' | 'fail'
  telegram: 'ok' | 'disabled'
  collector_last_seen: string | null
  analyzer_last_seen: string | null
}

export interface SemanticSearchResponse {
  query: string
  answer: string | null
  results: Incident[]
}

export interface EmbeddingProviderInfo {
  provider: 'gigachat' | 'local'
  model: string
  dimension: number
}

export const fetchEmbeddingProvider = () =>
  api.get<EmbeddingProviderInfo>('/settings/embedding-provider')

export const setEmbeddingProvider = (data: {
  provider: 'gigachat' | 'local'
  model: string
}) => api.post('/settings/embedding-provider', data)

export type DocsEngine = 'gigachat' | 'local'

export interface DocsAnswer {
  answer: string
  sources: string[]
  engine?: DocsEngine
}

export const askDocs = async (
  question: string,
  engine: DocsEngine = 'gigachat',
): Promise<DocsAnswer> => {
  const resp = await api.post<DocsAnswer>(
    '/docs/ask',
    { question, engine },
    { timeout: engine === 'local' ? 120000 : 30000 },
  )
  return resp.data
}

export type AiScope = 'overview' | 'metrics' | 'events'

export interface AiSituationResponse {
  answer: string
  scope: AiScope
  hours: number
  model: string
  generated_at: string
  sources: string[]
  stats: Record<string, unknown>
}

/** AI-сводка по данным мониторинга: LLM вызывается только по нажатию кнопки. */
export const askAiSituation = async (params: {
  scope: AiScope
  hours: number
}): Promise<AiSituationResponse> => {
  const resp = await api.post<AiSituationResponse>('/ai/situation', params, {
    timeout: 60000,
  })
  return resp.data
}

export interface IncidentAiResponse {
  answer: string
  incident_id: number
  model: string
  generated_at: string
  sources: string[]
}

/** Детальный AI-разбор одного инцидента: LLM вызывается только по нажатию. */
export const askAiIncident = async (incidentId: number): Promise<IncidentAiResponse> => {
  const resp = await api.post<IncidentAiResponse>(
    `/ai/incident/${incidentId}`,
    {},
    { timeout: 60000 },
  )
  return resp.data
}

export const DEMO_MODE = import.meta.env.VITE_DEMO_MODE === 'true'
export const DEMO_API_KEY = import.meta.env.VITE_DEMO_API_KEY ?? ''

export function isDemoMode(): boolean {
  return DEMO_MODE
}

export default api