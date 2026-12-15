import { NavLink } from 'react-router-dom'
import styles from '../../styles/app.module.css'
import { S } from '../../i18n/strings'

export interface PageDescriptor {
  name: string
  path: string
  icon: string
}

export const PAGES: PageDescriptor[] = [
  { name: S.navDashboard, path: '/dashboard', icon: '▦' },
  { name: S.navIncidents, path: '/incidents', icon: '▲' },
  { name: S.navMetrics, path: '/metrics', icon: '∿' },
  { name: S.navEvents, path: '/events', icon: '◉' },
  { name: S.navHealth, path: '/health', icon: '✚' },
  { name: S.navAbout, path: '/about', icon: 'ℹ' },
]

export function Sidebar({
  pages,
  open,
  onNavigate,
}: {
  pages: PageDescriptor[]
  open: boolean
  onNavigate?: () => void
}) {
  return (
    <nav className={`${styles.sidebar} ${open ? styles.sidebarOpen : ''}`}>
      <div className={styles.brand}>
        <span className={styles.brandMark}>
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6l7-3z" />
            <path d="M9 12l2 2 4-4" />
          </svg>
        </span>
        <span>{S.appTitle}</span>
      </div>
      <ul className={styles.navList}>
        {pages.map((page) => (
          <li key={page.path}>
            <NavLink
              to={page.path}
              onClick={onNavigate}
              className={({ isActive }) =>
                `${styles.navLink} ${isActive ? styles.navLinkActive : ''}`
              }
            >
              <span style={{ marginRight: 8 }}>{page.icon}</span>
              {page.name}
            </NavLink>
          </li>
        ))}
      </ul>
      <div className={styles.sidebarFooter}>SOC · Infra-Sentinel v0.1</div>
    </nav>
  )
}