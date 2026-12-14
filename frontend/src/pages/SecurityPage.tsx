/**
 * Страница событий безопасности.
 *
 * Отличие от Django: данные тянутся не через шаблон, а из хука useQuery,
 * который сам кэширует ответ и перезапрашивает по таймеру. Фильтры включены
 * в queryKey — при их изменении React Query считает это другим запросом
 * и подтягивает новые данные автоматически.
 *
 * Поля поиска в фильтрах намеренно нет: бэкенд не поддерживает отбор по
 * тексту лога (в SecurityEventFilter есть только event_type, source_ip,
 * severity, limit, offset). Поле, которое ничего не находит, вводило бы
 * в заблуждение.
 */
import { useState } from 'react'
import type { CSSProperties } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api, type SecurityEvent, type Severity } from '../services/api'
import { Spinner } from '../components/common'

type SeverityFilter = 'ALL' | Severity

/** Типы событий, которые умеет разбирать collector/security_log.py. */
const EVENT_TYPES = [
  'ssh_failed_login',
  'ssh_accepted_login',
  'ssh_invalid_user',
  'sudo_command',
  'session_opened',
] as const

export function SecurityPage() {
  const [severity, setSeverity] = useState<SeverityFilter>('ALL')
  const [eventType, setEventType] = useState<string>('')

  const {
    data: events,
    isLoading,
    isError,
    error,
  } = useQuery({
    queryKey: ['security-events', severity, eventType],
    queryFn: async () => {
      const params: Record<string, string> = { limit: '50' }
      if (severity !== 'ALL') params.severity = severity
      if (eventType) params.event_type = eventType
      const response = await api.get<SecurityEvent[]>('/security/events', { params })
      return response.data
    },
    refetchInterval: 30000,
  })

  if (isLoading) {
    return <Spinner label="Загрузка событий безопасности..." />
  }

  if (isError) {
    return (
      <div style={{ padding: 20 }}>
        <h2>События безопасности</h2>
        <p style={{ color: '#d32f2f' }}>
          Не удалось загрузить события: {error.message}
        </p>
      </div>
    )
  }

  return (
    <div>
      <h2>События безопасности</h2>

      <div
        style={{
          background: '#f8f9fa',
          padding: 15,
          borderRadius: 6,
          marginBottom: 20,
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
          gap: 15,
        }}
      >
        <div>
          <label style={{ display: 'block', marginBottom: 4, fontSize: 12, color: '#555' }}>
            Критичность
          </label>
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value as SeverityFilter)}
            style={selectStyle}
          >
            <option value="ALL">Все</option>
            <option value="LOW">LOW</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="HIGH">HIGH</option>
            <option value="CRITICAL">CRITICAL</option>
          </select>
        </div>

        <div>
          <label style={{ display: 'block', marginBottom: 4, fontSize: 12, color: '#555' }}>
            Тип события
          </label>
          <select
            value={eventType}
            onChange={(e) => setEventType(e.target.value)}
            style={selectStyle}
          >
            <option value="">Все типы</option>
            {EVENT_TYPES.map((type) => (
              <option key={type} value={type}>
                {type}
              </option>
            ))}
          </select>
        </div>
      </div>

      <h3>Найдено событий: {events?.length ?? 0}</h3>

      {events?.length === 0 && (
        <p style={{ color: '#666', fontSize: 14 }}>
          Нет событий с указанными фильтрами. Проверьте, что /var/log/auth.log доступен
          контейнеру collector — в Docker-развёртывании этого файла обычно нет.
        </p>
      )}

      {events && events.length > 0 && (
        <table style={tableStyle}>
          <thead>
            <tr style={{ background: '#f8f9fa' }}>
              <th style={thStyle}>ID</th>
              <th style={thStyle}>Тип</th>
              <th style={thStyle}>IP-адрес</th>
              <th style={thStyle}>Пользователь</th>
              <th style={thStyle}>Критичность</th>
              <th style={thStyle}>Время</th>
            </tr>
          </thead>
          <tbody>
            {events.map((event) => (
              <tr key={event.id} style={{ borderBottom: '1px solid #e3e6e8' }}>
                <td style={tdStyle}>{event.id}</td>
                <td style={tdStyle}>{event.event_type}</td>
                <td style={tdStyle}>{event.source_ip ?? '—'}</td>
                <td style={tdStyle}>{event.user ?? '—'}</td>
                <td style={tdStyle}>{event.severity}</td>
                <td style={tdStyle}>
                  <small>{new Date(event.timestamp).toLocaleString()}</small>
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
  width: '100%',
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