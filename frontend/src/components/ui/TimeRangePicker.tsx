import { S } from '../../i18n/strings'
import type { TimeRange } from '../../lib/format'
import styles from '../../styles/app.module.css'

const OPTIONS: { value: TimeRange; label: string }[] = [
  { value: '1h', label: S.range1h },
  { value: '6h', label: S.range6h },
  { value: '24h', label: S.range24h },
  { value: '7d', label: S.range7d },
]

export function TimeRangePicker({
  value,
  onChange,
}: {
  value: TimeRange
  onChange: (value: TimeRange) => void
}) {
  return (
    <div className={styles.segmented} role="group">
      {OPTIONS.map((opt) => (
        <button
          key={opt.value}
          type="button"
          className={`${styles.segmentedButton} ${
            value === opt.value ? styles.segmentedButtonActive : ''
          }`}
          onClick={() => onChange(opt.value)}
        >
          {opt.label}
        </button>
      ))}
    </div>
  )
}
