import { S } from '../i18n/strings'
import { Card } from '../components/ui'
import styles from '../styles/app.module.css'

const TECH = [
  'Python 3.11',
  'FastAPI',
  'SQLAlchemy',
  'PostgreSQL',
  'TimescaleDB',
  'Redis',
  'ChromaDB',
  'GigaChat',
  'scikit-learn',
  'React',
  'Vite',
  'TanStack Query',
  'Recharts',
  'Prometheus',
  'Loki',
  'Grafana',
  'Traefik',
  'Docker',
]

export function AboutPage() {
  return (
    <div className={styles.stack}>
      <div className={styles.pageHeader}>
        <h1 className={styles.pageTitle}>{S.pageAbout}</h1>
      </div>

      <Card title={S.appTitle}>
        <p style={{ margin: 0 }}>{S.aboutDescription}</p>
      </Card>

      <Card title={S.aboutTech}>
        <div className={styles.badgeList}>
          {TECH.map((t) => (
            <span key={t} className={styles.techBadge}>
              {t}
            </span>
          ))}
        </div>
      </Card>

      <Card title={S.aboutLinks}>
        <div className={styles.linkList}>
          <a className={styles.aboutLink} href="https://github.com/pystorm10x/infra-sentinel" target="_blank" rel="noreferrer">
            {S.aboutRepo} (GitHub)
          </a>
          {/* // # PORTFOLIO-TODO: replace with final repository URL */}
          <a className={styles.aboutLink} href="/docs" target="_blank" rel="noreferrer">
            {S.aboutDocs}
          </a>
          <a className={styles.aboutLink} href="/grafana/" target="_blank" rel="noreferrer">
            {S.aboutGrafana}
          </a>
        </div>
      </Card>
    </div>
  )
}
