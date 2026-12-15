import styles from '../../styles/app.module.css'

const CLASS: Record<string, string> = {
  OPEN: styles.badgeOpen,
  ACKNOWLEDGED: styles.badgeAck,
  FALSE_POSITIVE: styles.badgeFalse,
}

export function StatusBadge({ status }: { status: string }) {
  const cls = CLASS[status] ?? styles.badgeOpen
  const pulse = status === 'OPEN' ? styles.badgeDotPulse : ''
  return (
    <span className={`${styles.badge} ${cls}`}>
      <span className={`${styles.badgeDot} ${pulse}`} />
      {status}
    </span>
  )
}
