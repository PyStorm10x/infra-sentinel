import styles from '../../styles/app.module.css'

export function Skeleton({
  width = '100%',
  height = 16,
  style,
}: {
  width?: string | number
  height?: string | number
  style?: React.CSSProperties
}) {
  return <div className={styles.skeleton} style={{ width, height, ...style }} />
}

export function CardSkeleton({ height = 120 }: { height?: number }) {
  return (
    <div className={styles.card}>
      <Skeleton width="40%" height={12} />
      <div style={{ height: 10 }} />
      <Skeleton height={height} />
    </div>
  )
}
