import { Navigate, Route, Routes } from 'react-router-dom'
import { MainLayout } from './components/layout/MainLayout'
import { DashboardPage } from './pages/DashboardPage'
import { IncidentsPage } from './pages/IncidentsPage'
import { IncidentDetailPage } from './pages/IncidentDetailPage'
import { MetricsPage } from './pages/MetricsPage'
import { EventsPage } from './pages/EventsPage'
import { HealthPage } from './pages/HealthPage'
import { AboutPage } from './pages/AboutPage'
import { PAGES } from './pages'

function App() {
  return (
    <Routes>
      <Route element={<MainLayout pages={PAGES} />}>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/incidents" element={<IncidentsPage />} />
        <Route path="/incidents/:id" element={<IncidentDetailPage />} />
        <Route path="/metrics" element={<MetricsPage />} />
        <Route path="/events" element={<EventsPage />} />
        <Route path="/health" element={<HealthPage />} />
        <Route path="/about" element={<AboutPage />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Route>
    </Routes>
  )
}

export default App