import { S } from '../../i18n/strings'
import styles from '../../styles/app.module.css'

export function ErrorState({
  message,
  onRetry,
}: {
  message?: string
  onRetry?: () => void
}) {
  return (
    <div className={styles.errorState} role="alert">
      <div style={{ fontSize: 24 }}>!</div>
      <div>{S.errorLoad}</div>
      {message && <div className={styles.dim}>{message}</div>}
      {onRetry && (
        <button type="button" className={styles.button} onClick={onRetry}>
          {S.btnRetryRequest}
        </button>
      )}
    </div>
  )
}
