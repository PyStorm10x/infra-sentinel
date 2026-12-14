/**
 * Страница метрик системы.
 *
 * Метрики собирает сервис collector каждые 10 секунд (METRICS_INTERVAL_SECONDS).
 * Здесь показывается выборка последних записей с фильтром по имени метрики.
 *
 * Отличие от Django: данные приходят из хука useQuery, а не из контекста
 * шаблона. React Query кэширует ответ и перезапрашивает по таймеру.
 */
import { useState } from 'react'
import type { CSSProperties } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api, type Metric } from '../services/api'
import { Spinner } from '../components/common'

/**
 * Имена метрик, которые пишет collector.
 *
 * Список зафиксирован, а не выводится из данных: если подтянуть из ответа,
 * выпадающий список будет меняться от запроса к запросу и прыгать под курсором.
 */
const METRIC_NAMES = [
  'cpu.percent',
  'memory.percent',
  'memory.used_mb',
  'disk.usage.percent',
  'network.bytes_sent',
  'network.bytes_recv',
  'system.load_average',
] as const

export function MetricsPage() {
  const [metricName, setMetricName] = useState<string>('')

  const {
    data: metrics,
    isLoading,
    isError,
    error,
  } = useQuery({
    queryKey: ['metrics', metricName],
    queryFn: async () => {
      const params: Record<string, string> = { limit: '100' }
      if (metricName) params.metric_name = metricName
      const response = await api.get<Metric[]>('/metrics', { params })
      return response.data
    },
    refetchInterval: 30000,
  })

  if (isLoading) {
    return <Spinner label="Загрузка метрик..." />
  }

  if (isError) {
    return (
      <div style={{ padding: 20 }}>
        <h2>Метрики системы</h2>
        <p style={{ color: '#d32f2f' }}>Не удалось загрузить метрики: {error.message}</p>
      </div>
    )
  }

  return (
    <div>
      <h2>Метрики системы</h2>

      <div style={{ marginBottom: 20 }}>
        <label style={{ display: 'block', marginBottom: 4, fontSize: 12, color: '#555' }}>
          Метрика
        </label>
        <select
          value={metricName}
          onChange={(e) => setMetricName(e.target.value)}
          style={{ ...selectStyle, width: 'auto', minWidth: 240 }}
        >
          <option value="">Все метрики</option>
          {METRIC_NAMES.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
      </div>

      <h3>Последние записей: {metrics?.length ?? 0}</h3>

      {metrics?.length === 0 && (
        <p style={{ color: '#666', fontSize: 14 }}>
          Метрики не поступали. Проверьте, что контейнер collector запущен
          (docker compose ps).
        </p>
      )}

      {metrics && metrics.length > 0 && (
        <table style={tableStyle}>
          <thead>
            <tr style={{ background: '#f8f9fa' }}>
              <th style={thStyle}>Метрика</th>
              <th style={thStyle}>Хост</th>
              <th style={thStyle}>Значение</th>
              <th style={thStyle}>Метки</th>
              <th style={thStyle}>Время</th>
            </tr>
          </thead>
          <tbody>
            {metrics.map((metric) => (
              <tr key={metric.id} style={{ borderBottom: '1px solid #e3e6e8' }}>
                <td style={tdStyle}>{metric.metric_name}</td>
                <td style={tdStyle}>{metric.host}</td>
                <td style={tdStyle}>{metric.value.toFixed(2)}</td>
                {/* labels — свободный словарь JSONB: номер ядра, точка монтирования
                    диска, период загрузки. Показываем только когда не пуст. */}
                <td style={tdStyle}>
                  <small>
                    {Object.keys(metric.labels).length > 0
                      ? JSON.stringify(metric.labels)
                      : '—'}
                  </small>
                </td>
                <td style={tdStyle}>
                  <small>{new Date(metric.timestamp).toLocaleString()}</small>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

const selectStyle: CSSProperties = {
  padding: 6,
  border: '1px solid #ddd',
  borderRadius: 4,
}

const tableStyle: CSSProperties = {
  width: '100%',
  borderCollapse: 'collapse',
}

const thStyle: CSSProperties = {
  padding: 8,
  textAlign: 'left',
  fontSize: 13,
}

const tdStyle: CSSProperties = {
  padding: 8,
  fontSize: 13,
}