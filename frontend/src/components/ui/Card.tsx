import type { ReactNode } from 'react'
import styles from '../../styles/app.module.css'

export function Card({
  title,
  children,
  className,
}: {
  title?: string
  children: ReactNode
  className?: string
}) {
  return (
    <section className={`${styles.card} ${className ?? ''}`}>
      {title && <h3 className={styles.cardTitle}>{title}</h3>}
      {children}
    </section>
  )
}
