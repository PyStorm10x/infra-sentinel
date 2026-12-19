import type { CSSProperties, ReactNode } from 'react'
import styles from '../../styles/app.module.css'

export function KpiCard({
  label,
  value,
  hint,
  accent,
}: {
  label: string
  value: ReactNode
  hint?: string
  accent?: string
}) {
  const style = accent
    ? ({ '--color-accent-stripe': accent } as CSSProperties)
    : undefined
  return (
    <div className={styles.kpiCard} style={style}>
      <div className={styles.kpiLabel}>{label}</div>
      <div className={styles.kpiValue}>{value}</div>
      {hint && <div className={styles.kpiHint}>{hint}</div>}
    </div>
  )
}
