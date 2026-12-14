/**
 * Главная страница — дашборд состояния системы.
 *
 * Показывает две вещи: доступен ли API и последние показания ключевых
 * метрик. Это точка входа: отсюда видно, работает ли вся система целиком.
 *
 * Статус опрашивается отдельно от метрик намеренно. Если API лежит, запрос
 * метрик тоже упадёт — но тогда интерфейс показал бы только ошибку, и было
 * непонятно, что именно недоступно.
 */
import { useEffect, useState } from 'react'
import type { CSSProperties } from 'react'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { api, type Metric } from '../services/api'
import { Spinner } from '../components/common'

type SystemStatus = 'checking' | 'healthy' | 'unhealthy'

/** Метрики, которые показываются плитками на дашборде. */
const HIGHLIGHTED_METRICS = [
  'cpu.percent',
  'memory.percent',
  'disk.usage.percent',
  'system.load_average',
]

export function HomePage() {
  const [status, setStatus] = useState<SystemStatus>('checking')

  // Проверка живости через axios, а не через api: у api baseURL '/api/v1',
  // а /health объявлен в корне FastAPI, без префикса.
  useEffect(() => {
    let cancelled = false

    const checkHealth = async () => {
      try {
        await axios.get('/health', { timeout: 5000 })
        if (!cancelled) setStatus('healthy')
      } catch {
        if (!cancelled) setStatus('unhealthy')
      }
    }

    checkHealth()
    const interval = setInterval(checkHealth, 30000)

    // Отмена нужна, чтобы не вызывать setState у размонтированного
    // компонента: React предупреждает об этом в консоли.
    return () => {
      cancelled = true
      clearInterval(interval)
    }
  }, [])

  const { data: metrics, isLoading } = useQuery({
    queryKey: ['dashboard-metrics'],
    queryFn: async () => {
      const response = await api.get<Metric[]>('/metrics', { params: { limit: 100 } })
      return response.data
    },
    refetchInterval: 15000,
  })

  // Из всего списка берётся самое свежее значение каждой метрики:
  // collector пишет их пачками, и в выборке будет по несколько записей на имя.
  const latestByName = new Map<string, Metric>()
  for (const metric of metrics ?? []) {
    if (!latestByName.has(metric.metric_name)) {
      latestByName.set(metric.metric_name, metric)
    }
  }

  const statusView = {
    checking: { color: '#b26a00', label: 'Проверка...' },
    healthy: { color: '#2e7d32', label: 'Система работает' },
    unhealthy: { color: '#d32f2f', label: 'API недоступен' },
  }[status]

  if (isLoading) {
    return <Spinner label="Загрузка дашборда..." />
  }

  return (
    <div>
      <h2>Дашборд Infra-Sentinel</h2>

      <div
        style={{
          padding: 15,
          background: '#f8f9fa',
          borderRadius: 8,
          marginBottom: 20,
        }}
      >
        <div style={{ fontSize: 18, color: statusView.color, fontWeight: 600 }}>
          {statusView.label}
        </div>
        <div style={{ fontSize: 12, color: '#666' }}>Состояние API</div>
      </div>

      <h3>Ключевые метрики</h3>

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
          gap: 15,
        }}
      >
        {HIGHLIGHTED_METRICS.map((name) => {
          const metric = latestByName.get(name)
          return (
            <div key={name} style={cardStyle}>
              <div style={{ fontSize: 12, color: '#666', marginBottom: 5 }}>{name}</div>
              <div style={{ fontSize: 24, fontWeight: 'bold', color: '#333' }}>
                {metric ? metric.value.toFixed(1) : '—'}
              </div>
              <div style={{ fontSize: 11, color: '#888', marginTop: 3 }}>
                {metric ? metric.host : 'нет данных'}
              </div>
            </div>
          )
        })}
      </div>

      <p style={{ color: '#666', fontSize: 13, marginTop: 20 }}>
        Подробности — на вкладках «Метрики», «События безопасности» и «Инциденты».
        Полноценные графики доступны в Grafana:{' '}
        <a href="/grafana/" style={{ color: '#1976d2' }}>http://localhost/grafana/</a>
      </p>
    </div>
  )
}

const cardStyle: CSSProperties = {
  padding: 15,
  background: '#fff',
  border: '1px solid #e3e6e8',
  borderRadius: 6,
  textAlign: 'center',
}
