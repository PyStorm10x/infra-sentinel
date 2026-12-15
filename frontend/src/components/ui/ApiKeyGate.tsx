import { useState } from 'react'
import { DEMO_API_KEY, isDemoMode } from '../../services/api'
import { S } from '../../i18n/strings'
import styles from '../../styles/app.module.css'

export function ApiKeyGate({
  onDone,
  onClose,
}: {
  onDone: () => void
  onClose?: () => void
}) {
  const [key, setKey] = useState('')
  const [saved, setSaved] = useState(false)

  const submit = () => {
    const trimmed = key.trim()
    if (!trimmed) return
    localStorage.setItem('admin_api_key', trimmed)
    window.dispatchEvent(new Event('api-key-changed'))
    setSaved(true)
    onDone()
  }

  return (
    <div className={styles.modalBackdrop} onClick={onClose}>
      <div className={styles.modal} onClick={(e) => e.stopPropagation()}>
        <h2 style={{ marginTop: 0, fontSize: 18 }}>{S.apiKeyTitle}</h2>
        <p className={styles.muted} style={{ marginTop: 0 }}>
          {S.apiKeyHint}
        </p>
        <input
          type="password"
          className={styles.input}
          style={{ width: '100%' }}
          value={key}
          onChange={(e) => setKey(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && submit()}
          placeholder="X-API-Key"
        />
        {isDemoMode() && (
          <div className={styles.dim} style={{ marginTop: 6 }}>
            {S.demoKeyPrefix}
            {DEMO_API_KEY}
          </div>
        )}
        {saved && (
          <div className={styles.dim} style={{ marginTop: 6, color: 'var(--ok)' }}>
            {S.apiKeySaved}
          </div>
        )}
        <div className={styles.row} style={{ marginTop: 14, justifyContent: 'flex-end' }}>
          {onClose && (
            <button type="button" className={styles.button} onClick={onClose}>
              {S.close}
            </button>
          )}
          <button type="button" className={`${styles.button} ${styles.buttonPrimary}`} onClick={submit}>
            {S.btnSaveKey}
          </button>
        </div>
      </div>
    </div>
  )
}
