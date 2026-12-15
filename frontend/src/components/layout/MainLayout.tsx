import { useEffect, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { Header } from '../common/Header'
import { Sidebar } from '../common/Sidebar'
import type { PageDescriptor } from '../common/Sidebar'
import { ApiKeyGate } from '../ui/ApiKeyGate'
import { S } from '../../i18n/strings'
import { isDemoMode } from '../../services/api'
import styles from '../../styles/app.module.css'

export function MainLayout({ pages }: { pages: PageDescriptor[] }) {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [keyGateOpen, setKeyGateOpen] = useState(false)
  const location = useLocation()

  useEffect(() => {
    setSidebarOpen(false)
  }, [location.pathname])

  return (
    <div className={styles.layout}>
      <Sidebar pages={pages} open={sidebarOpen} onNavigate={() => setSidebarOpen(false)} />
      {sidebarOpen && (
        <div className={styles.overlay} onClick={() => setSidebarOpen(false)} />
      )}
      <div className={styles.main}>
        <Header
          onMenuClick={() => setSidebarOpen((v) => !v)}
          onApiKeyClick={() => setKeyGateOpen(true)}
        />
        <div className={styles.content}>
          {isDemoMode() && <div className={styles.demoBanner}>{S.demoBanner}</div>}
          <Outlet />
        </div>
      </div>
      {keyGateOpen && (
        <ApiKeyGate
          onDone={() => setKeyGateOpen(false)}
          onClose={() => setKeyGateOpen(false)}
        />
      )}
    </div>
  )
}