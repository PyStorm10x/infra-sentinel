import { useEffect, useState } from 'react'
import { S } from '../../i18n/strings'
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
      <span className={styles.brandMark}>🛡</span>
      <div className={styles.topbarTitle}>
        <strong style={{ color: 'var(--text)' }}>{S.appTitle}</strong>
        <span style={{ marginLeft: 10 }}>{S.appSubtitle}</span>
      </div>
      <div className={styles.topbarRight}>
        <button type="button" className={styles.apiKeyButton} onClick={onApiKeyClick}>
          <span className={`${styles.dot} ${hasKey ? styles.dotOk : ''}`} />
          <span>{hasKey ? S.apiKeySet : S.apiKeyMissing}</span>
        </button>
        <ThemeToggle />
      </div>
    </header>
  )
}