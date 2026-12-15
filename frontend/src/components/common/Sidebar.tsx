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
        <span className={styles.brandMark}>🛡</span>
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