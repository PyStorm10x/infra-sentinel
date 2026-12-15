import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { S } from '../../i18n/strings'
import { api } from '../../services/api'
import type { StatusResponse } from '../../services/api'
import { ThemeToggle } from '../ui/ThemeToggle'
import styles from '../../styles/app.module.css'

export function Header({
  onMenuClick,
  onApiKeyClick,
}: {
  onMenuClick: () => void
  onApiKeyClick: () => void
}) {
  const [hasKey, setHasKey] = useState(false)
  const statusQ = useQuery({
    queryKey: ['status'],
    queryFn: async () => (await api.get<StatusResponse>('/status')).data,
    refetchInterval: 15000,
  })
  const healthy = Boolean(
    statusQ.data &&
      statusQ.data.db === 'ok' &&
      statusQ.data.redis === 'ok' &&
      statusQ.data.chroma === 'ok' &&
      statusQ.data.llm !== 'fail',
  )

  useEffect(() => {
    const sync = () => setHasKey(Boolean(localStorage.getItem('admin_api_key')))
    sync()
    window.addEventListener('api-key-changed', sync)
    window.addEventListener('api-key-cleared', sync)
    window.addEventListener('storage', sync)
    return () => {
      window.removeEventListener('api-key-changed', sync)
      window.removeEventListener('api-key-cleared', sync)
      window.removeEventListener('storage', sync)
    }
  }, [])

  return (
    <header className={styles.topbar}>
      <button
        type="button"
        className={styles.hamburger}
        onClick={onMenuClick}
        aria-label="Menu"
      >
        ☰
      </button>
      <div className={styles.topbarTitle}>
        <strong>{S.appTitle}</strong>
        <span style={{ marginLeft: 10 }}>{S.appSubtitle}</span>
      </div>
      <div className={styles.topbarRight}>
        <span
          className={styles.healthPill}
          title={healthy ? 'All systems operational' : 'Some services degraded'}
        >
          <span className={`${styles.healthDot} ${healthy ? styles.healthDotOk : ''}`} />
          {healthy ? 'Healthy' : 'Degraded'}
        </span>
        <button type="button" className={styles.apiKeyButton} onClick={onApiKeyClick}>
          <span className={`${styles.dot} ${hasKey ? styles.dotOk : ''}`} />
          <span>{hasKey ? S.apiKeySet : S.apiKeyMissing}</span>
        </button>
        <ThemeToggle />
      </div>
    </header>
  )
}