import os

content = """import React, { useEffect, useState } from 'react'
import { useQuery, useMutation } from '@tanstack/react-query'
import { api, Incident } from '../services/api'
import { Spinner } from '../common'

interface IncidentsPageProps {
  className?: string;
}

export const IncidentsPage: React.FC<IncidentsPageProps> = ({ className }) => {
  const [severity, setSeverity] = useState<'ALL' | 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'>('ALL');
  const [status, setStatus] = useState<'ALL' | 'OPEN' | 'ACKNOWLEDGED'>('ALL');
  const [search, setSearch] = useState('');

  const { data: incidents, isLoading: incidentsLoading, refetch } = useQuery({
    queryKey: ['incidents', severity, status, search],
    queryFn: async () => {
      const params: any = { limit: 50 };
      if (severity !== 'ALL') params.severity = severity;
      if (status !== 'ALL') params.status = status;
      if (search) params.search = search;
      const response = await api.get<Incident[]>('/api/v1/incidents', { params });
      return response;
    },
    refetchInterval: 30000,
    retry: 2,
  });

  const { mutate: acknowledgeMutation, isPending: isAcknowledging, error: acknowledgeError } = useMutation({
    mutationFn: async (incidentId: number) => {
      return await api.post(`/api/v1/incidents/${incidentId}/acknowledge`, {
        acknowledged_by: 'user-admin',
      });
    },
    onSuccess: () => {
      refetch();
    },
  });

  if (incidentsLoading) {
    return (
      <div className={className || ''}>
        <div style={{ textAlign: 'center', padding: '40px' }}>
          <Spinner /> <p style={{ marginTop: 15, color: #666 }}>Загрузка инцидентов...</p>
        </div>
      </div>
    );
  }

  return (
    <div className={className || ''}>
      <div style={{ marginBottom: 20 }}>
        <div style={{ background: #f8f9fa, padding: 15px, borderRadius: 6, marginBottom: 20 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 15 }}>
            <div>
              <label style={{ display: 'block', marginBottom: 4, fontSize: 12, color: #555 }}>Severity:</label>
              <select
                onChange={(e) => setSeverity(e.target.value as any)}
                style={{ width: '100%', padding: 6, border: 1px solid #ddd, borderRadius: 4 }}
              >
                <option value='ALL'>Все</option>
                <option value='LOW'>LOW</option>
                <option value='MEDIUM'>MEDIUM</option>
                <option value='HIGH'>HIGH</option>
                <option value='CRITICAL'>CRITICAL</option>
              </select>
            </div>
            <div>
              <label style={{ display: 'block', marginBottom: 4, fontSize: 12, color: #555 }}>Status:</label>
              <select
                onChange={(e) => setStatus(e.target.value as any)}
                style={{ width: '100%', padding: 6, border: 1px solid #ddd, borderRadius: 4 }}
              >
                <option value='ALL'>Все</option>
                <option value='OPEN'>OPEN</option>
                <option value='ACKNOWLEDGED'>ACKNOWLEDGED</option>
              </select>
            </div>
            <div>
              <label style={{ display: 'block', marginBottom: 4, fontSize: 12, color: #555 }}>Поиск:</label>
              <input
                type='text'
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                style={{ width: '100%', padding: 6, border: 1px solid #ddd, borderRadius: 4 }}
                placeholder='Поиск по заголовку...'
              />
            </div>
          </div>
        </div>
      </div>

      <div>
        <h3>📋 Инциденты ({incidents.length})</h3>
        {incidents.length === 0 && (
          <p style={{ color: #666, fontSize: 14 }}>Нет инцидентов с указанными фильтрами</p>
        )}
        {incidents.length > 0 && (
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Заголовок</th>
                <th>Severity</th>
                <th>Статус</th>
                <th>Обновлено</th>
                <th>Действия</th>
              </tr>
            </thead>
            <tbody>
              {incidents.map((incident) => (
                <tr key={incident.id} style={{ borderBottom: '1px solid #e3e6e8' }}>
                  <td style={{ fontFamily: 'monospace', fontSize: 12 }}>{incident.id}</td>
                  <td>
                    <a href={`/incidents/${incident.id}`} style={{ color: #0052cc, textDecoration: 'none' }}>
                      {incident.title || 'Без заголовка'}
                    </a>
                  </td>
                  <td>
                    <span className={['severity-', incident.severity.toLowerCase()].join('')}>{incident.severity}</span>
                  </td>
                  <td>
                    {incident.status === 'OPEN' ? (
                      <span style={{ color: #d32f2f, fontWeight: 600 }}>OPEN</span>
                    ) : (
                      <span style={{ color: #2e7d32, fontWeight: 600 }}>ACKNOWLEDGED</span>
                    )}
                  </td>
                  <td>
                    <small>{new Date(incident.timestamp).toLocaleString()}</small>
                  </td>
                  <td>
                    {incident.status === 'OPEN' && (
                      <button
                        className='btn btn-primary'
                        onClick={() => acknowledgeMutation(incident.id)}
                        disabled={isAcknowledging}
                        style={{ fontSize: 11 }}
                      >
                        {isAcknowledging ? 'Подтверждаем...' : 'Принять'}
                      </button>
                    )}
                    {incident.status === 'ACKNOWLEDGED' && (
                      <span style={{ color: #666, fontSize: 11 }}>✓ Принят</span>
                    )}
                  </td>
                </tr>
              ))
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
"""

os.makedirs('/d/Dev/infra-sentinel/frontend/src/pages', exist_ok=True)
with open('/d/Dev/infra-sentinel/frontend/src/pages/IncidentsPage.tsx', 'w', encoding='utf-8') as f:
    f.write(content)
print('IncidentsPage.tsx created successfully')
