import { useEffect, useRef } from 'react'
import type { Incident } from '../services/api'

export function useIncidentStream(onIncident: (incident: Incident) => void): void {
  const callbackRef = useRef(onIncident)
  callbackRef.current = onIncident

  useEffect(() => {
    if (typeof EventSource === 'undefined') return
    const source = new EventSource('/api/v1/incidents/stream')
    const handler = (event: MessageEvent) => {
      try {
        callbackRef.current(JSON.parse(event.data) as Incident)
      } catch {
        // ignore malformed events
      }
    }
    source.addEventListener('incident', handler as EventListener)
    return () => {
      source.removeEventListener('incident', handler as EventListener)
      source.close()
    }
  }, [])
}
