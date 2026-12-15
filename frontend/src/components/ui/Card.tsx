import type { ReactNode } from 'react'
import styles from '../../styles/app.module.css'

export function Card({
  title,
  children,
  className,
  interactive,
}: {
  title?: string
  children: ReactNode
  className?: string
  interactive?: boolean
}) {
  return (
    <section
      className={`${styles.card} ${interactive ? styles.cardInteractive : ''} ${className ?? ''}`}
    >
      {title && <h3 className={styles.cardTitle}>{title}</h3>}
      {children}
    </section>
  )
}
