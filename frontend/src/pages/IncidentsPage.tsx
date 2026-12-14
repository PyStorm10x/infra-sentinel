import { useState } from 'react';
import axios from 'axios';
import type { CSSProperties } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type Incident, type Severity } from '../services/api'
import { ApiKeyGate } from '../components/ApiKeyGate'
import { Spinner } from '../components/common'

type SeverityFilter = 'ALL' | Severity
type StatusFilter = 'ALL' | 'OPEN' | 'ACKNOWLEDGED'

/**
 * Страница инцидентов: список с фильтрами и действием «принять к сведению».
 *
 * Отличие от Django: здесь данные тянутся не через шаблон, а из хука useQuery,
 * который сам кэширует ответ и перезапрашивает по таймеру. Фильтры передаются
 * в queryKey — при их изменении React Query считает это другим запросом
 * и подтягивает новые данные автоматически.
 *
 * Чтение (GET) публичное — таблица грузится без ключа. Ключ нужен только
 * для acknowledge: при 401 показываем форму ввода (ApiKeyGate).
 */
export function IncidentsPage() {
  const [severity, setSeverity] = useState<SeverityFilter>('ALL')
  const [status, setStatus] = useState<StatusFilter>('ALL')
  const [showKeyForm, setShowKeyForm] = useState(false)
  const queryClient = useQueryClient()

  const {
    data: incidents,
    isLoading,
    isError,
    error,
  } = useQuery({
    queryKey: ['incidents', severity, status],
    queryFn: async () => {
      const params: Record<string, string> = { limit: '50' }
      if (severity !== 'ALL') params.severity = severity
      if (status !== 'ALL') params.status = status
      // response.data, а не response: axios возвращает объект-обёртку
      // со статусом и заголовками, а сами данные лежат в поле data.
      const response = await api.get<Incident[]>('/incidents', { params })
      return response.data
    },
    refetchInterval: 30000,
  })

  // Мутация — это запрос, который меняет данные, в отличие от query (только чтение).
  const { mutate: acknowledge, isPending: isAcknowledging } = useMutation({
    mutationFn: async (incidentId: number) => {
      await api.post(`/incidents/${incidentId}/acknowledge`, {
        acknowledged_by: 'web-ui',
      })
    },
    onSuccess: () => {
      // Инвалидация кэша: React Query помечает все запросы с префиксом
      // 'incidents' устаревшими и сам перезапрашивает открытые списки.
      // Отдельный refetch здесь не нужен.
      void queryClient.invalidateQueries({ queryKey: ['incidents'] })
    },
    onError: (err) => {
      // 401: ключа нет или он неверный. Response-интерцептор уже почистил
      // localStorage — остаётся показать форму ввода.
      if (axios.isAxiosError(err) && err.response?.status === 401) {
        setShowKeyForm(true)
      }
    },
  })

  if (isLoading) {
    return <Spinner label="Загрузка инцидентов..." />
  }

  if (isError) {
    return (
      <div style={{ padding: 20 }}>
        <h2>Инциденты</h2>
        <p style={{ color: '#d32f2f' }}>
          Не удалось загрузить инциденты: {error.message}
        </p>
      </div>
    )
  }

  return (
    <div>
      <h2>Инциденты</h2>

      {showKeyForm && (
        <ApiKeyGate
          onDone={() => {
            setShowKeyForm(false)
            void queryClient.invalidateQueries({ queryKey: ['incidents'] })
          }}
        />
      )}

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
            Статус
          </label>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value as StatusFilter)}
            style={selectStyle}
          >
            <option value="ALL">Все</option>
            <option value="OPEN">OPEN</option>
            <option value="ACKNOWLEDGED">ACKNOWLEDGED</option>
          </select>
        </div>
      </div>

      <h3>Найдено инцидентов: {incidents?.length ?? 0}</h3>

      {incidents?.length === 0 && (
        <p style={{ color: '#666', fontSize: 14 }}>Нет инцидентов с указанными фильтрами</p>
      )}

      {incidents && incidents.length > 0 && (
        <table style={tableStyle}>
          <thead>
            <tr style={{ background: '#f8f9fa' }}>
              <th style={thStyle}>ID</th>
              <th style={thStyle}>Заголовок</th>
              <th style={thStyle}>Критичность</th>
              <th style={thStyle}>Статус</th>
              <th style={thStyle}>Время</th>
              <th style={thStyle}>Действие</th>
            </tr>
          </thead>
          <tbody>
            {incidents.map((incident) => (
              <tr key={incident.id} style={{ borderBottom: '1px solid #e3e6e8' }}>
                <td style={tdStyle}>{incident.id}</td>
                <td style={tdStyle}>
                  <div>{incident.title}</div>
                  {/* Признак запасного разбора: нейросеть была недоступна. */}
                  {incident.llm_fallback && (
                    <small style={{ color: '#b26a00' }}>
                      без разбора нейросетью
                    </small>
                  )}
                </td>
                <td style={tdStyle}>{incident.severity}</td>
                <td style={tdStyle}>
                  {incident.status === 'OPEN' ? (
                    <span style={{ color: '#d32f2f', fontWeight: 600 }}>OPEN</span>
                  ) : (
                    <span style={{ color: '#2e7d32', fontWeight: 600 }}>ACKNOWLEDGED</span>
                  )}
                </td>
                <td style={tdStyle}>
                  <small>{new Date(incident.timestamp).toLocaleString()}</small>
                </td>
                <td style={tdStyle}>
                  {incident.status === 'OPEN' ? (
                    <button
                      type="button"
                      onClick={() => acknowledge(incident.id)}
                      disabled={isAcknowledging}
                      style={buttonStyle}
                    >
                      Принять
                    </button>
                  ) : (
                    <span style={{ color: '#666', fontSize: 11 }}>Принят</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

// Стили вынесены в константы, чтобы не переписывать одинаковые объекты
// в каждой ячейке таблицы.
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
  verticalAlign: 'top',
}

const buttonStyle: CSSProperties = {
  padding: '4px 10px',
  fontSize: 12,
  cursor: 'pointer',
}
