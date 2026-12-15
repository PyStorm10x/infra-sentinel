import styles from '../../styles/app.module.css'

export function Toast({ message, onClose }: { message: string; onClose: () => void }) {
  if (!message) return null
  return (
    <div className={styles.toast} role="status" onClick={onClose}>
      {message}
    </div>
  )
}
