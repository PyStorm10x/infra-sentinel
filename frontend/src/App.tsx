/**
 * Корневой компонент: определяет маршруты и раскладку.
 *
 * Что здесь происходит (если вы работаете с react-router-dom впервые):
 *
 * Routes — таблица соответствий «путь → компонент». Ищется первое совпадение,
 * и он отрисовывается. Маршрут без атрибута path (ниже, только с element) —
 * это раскладка: MainLayout рисуется один раз, а внутрь него через <Outlet />
 * подставляется страница текущего маршрута.
 *
 * Получается такая схема:
 *
 *   http://localhost:5173/incidents
 *     └── MainLayout (шапка + боковое меню)
 *           └── <Outlet /> → IncidentsPage
 *
 * За счёт этого шапка не перерисовывается при переходе между страницами:
 * её состояние сохраняется, а переключение выглядит мгновенным.
 */
import { Navigate, Route, Routes } from 'react-router-dom'
import { MainLayout } from './components/layout/MainLayout'
import { HomePage } from './pages/HomePage'
import { MetricsPage } from './pages/MetricsPage'
import { SecurityPage } from './pages/SecurityPage'
import { IncidentsPage } from './pages/IncidentsPage'
import { PAGES } from './pages'

function App() {
  return (
    <Routes>
      <Route element={<MainLayout pages={PAGES} />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/metrics" element={<MetricsPage />} />
        <Route path="/security" element={<SecurityPage />} />
        <Route path="/incidents" element={<IncidentsPage />} />
        {/* Любой неизвестный путь — на дашборд. Без этой строки интерфейс
            показал бы пустой экран, что выглядит как поломка. */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}

export default App