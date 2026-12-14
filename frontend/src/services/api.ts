/**
 * Клиент API и типы данных бэкенда.
 *
 * Почему baseURL относительный ('/api/v1'), а не 'http://localhost:8000':
 *
 * Запросы идут через прокси-сервер Vite (см. server.proxy в vite.config.ts).
 * Браузер видит один и тот же origin — localhost:5173 — и не запускает CORS-
 * проверку. Прокси на своей стороне подставляет заголовок X-API-Key, поэтому
 * ключ не попадает в собираемый бандл и не виден в DevTools.
 *
 * В production эту роль берёт на себя nginx (frontend/nginx.conf).
 */
import axios from 'axios';

/**
 * Axios-инстанс с настроенным baseURL.
 *
 * Экспортируется как именованный, а не default: так импорт на месте чтения
 * показывает источник — `import { api } from '../services/api'`. С default
 * импортом строка `import api from ...` выглядит так, будто api — это модуль.
 */
export const api = axios.create({
  baseURL: '/api/v1',
  timeout: 10000,
})

// ─── Типы данных ───
//
// Соответствуют Pydantic-схемам в infra_sentinel/api/schemas.py.
// Если поле там изменится, его нужно изменить и здесь — иначе TypeScript
// молча пропустит несовпадение, а интерфейс покажет пустоту.

/** Замер метрики системы (Pydantic-схема MetricResponse). */
export interface Metric {
  id: number;
  timestamp: string;
  metric_name: string;
  value: number;
  host: string;
  labels: Record<string, unknown>;
}

/** Событие безопасности из системного лога (SecurityEventResponse). */
export interface SecurityEvent {
  id: number;
  timestamp: string;
  source_ip: string | null;
  event_type: string;
  user: string | null;
  raw_log: string;
  severity: Severity;
  host: string;
}

/** Инцидент — результат разбора нейросетью (IncidentResponse). */
export interface Incident {
  id: number;
  timestamp: string;
  title: string;
  description: string | null;
  incident_type: string | null;
  severity: Severity;
  mitre_technique_id: string | null;
  recommended_action: string | null;
  explanation: string | null;
  status: IncidentStatus;
  acknowledged_at: string | null;
  acknowledged_by: string | null;
  /** true — нейросеть была недоступна, инцидент собран запасным правилом. */
  llm_fallback: boolean;
}

export type Severity = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
export type IncidentStatus = 'OPEN' | 'ACKNOWLEDGED'

export default api;