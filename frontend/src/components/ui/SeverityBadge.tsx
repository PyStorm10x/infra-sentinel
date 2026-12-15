import styles from '../../styles/app.module.css'

const CLASS: Record<string, string> = {
  LOW: styles.badgeLow,
  MEDIUM: styles.badgeMedium,
  HIGH: styles.badgeHigh,
  CRITICAL: styles.badgeCritical,
}

export function SeverityBadge({ severity }: { severity: string }) {
  const cls = CLASS[severity] ?? styles.badgeLow
  return (
    <span className={`${styles.badge} ${cls}`}>
      <span className={styles.badgeDot} />
      {severity}
    </span>
  )
}
