import { S } from '../../i18n/strings'
import styles from '../../styles/app.module.css'

export function EmptyState({
  title = S.emptyDefault,
  hint = S.emptyHint,
  icon = '∅',
}: {
  title?: string
  hint?: string
  icon?: string
}) {
  return (
    <div className={styles.emptyState}>
      <div className={styles.emptyIcon}>{icon}</div>
      <div>{title}</div>
      {hint && <div className={styles.dim}>{hint}</div>}
    </div>
  )
}
