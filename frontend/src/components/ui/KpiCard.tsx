import type { CSSProperties, ReactNode } from 'react'
import styles from '../../styles/app.module.css'

export function KpiCard({
  label,
  value,
  hint,
  accent,
  trend,
  sparkline,
}: {
  label: string
  value: ReactNode
  hint?: string
  accent?: string
  /** Дельта vs предыдущий период. Положительная = рост. */
  trend?: number
  /** Мини-график тренда под значением. */
  sparkline?: ReactNode
}) {
  const style = accent
    ? ({ '--color-accent-stripe': accent } as CSSProperties)
    : undefined

  // Тренд: зелёный при падении «плохих» метрик мы не различаем здесь —
  // вызывающая сторона передаёт уже «хорошую» дельту. Здесь только стрелка.
  const trendArrow =
    trend === undefined || trend === 0 ? '→' : trend > 0 ? '↑' : '↓'
  const trendClass =
    trend === undefined || trend === 0
      ? styles.kpiTrendFlat
      : trend > 0
        ? styles.kpiTrendUp
        : styles.kpiTrendDown

  return (
    <div className={styles.kpiCard} style={style}>
      <div className={styles.kpiLabel}>{label}</div>
      <div className={styles.kpiValueRow}>
        <div className={styles.kpiValue}>{value}</div>
        {trend !== undefined && (
          <span className={`${styles.kpiTrend} ${trendClass}`} aria-label={`тренд ${trend}`}>
            {trendArrow}
          </span>
        )}
      </div>
      {sparkline && <div className={styles.kpiSparkline}>{sparkline}</div>}
      {hint && <div className={styles.kpiHint}>{hint}</div>}
    </div>
  )
}
