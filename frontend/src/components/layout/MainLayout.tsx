/**
 * Раскладка приложения: боковое меню слева, содержимое справа.
 *
 * Как работает <Outlet />: этот компонент отрисовывается один раз, а внутрь
 * него react-router подставляет страницу текущего маршрута. За счёт этого
 * меню не перерисовывается при переходах, а состояние страниц сохраняется.
 *
 * Аналогия с Django: это base.html с блоком {% block content %}, только
 * связь идёт через компонент-обёртку, а не через наследование шаблонов.
 */
import { Outlet } from 'react-router-dom'
import { Header } from '../common/Header'
import { Sidebar } from '../common/Sidebar'

interface MainLayoutProps {
  /** Страницы для бокового меню. */
  pages: { name: string; path: string }[]
}

export function MainLayout({ pages }: MainLayoutProps) {
  return (
    <div style={layoutStyle}>
      <Sidebar pages={pages} />
      <main style={mainStyle}>
        <Header />
        <Outlet />
      </main>
    </div>
  )
}

const layoutStyle = {
  display: 'flex',
  minHeight: '100vh',
}

const mainStyle = {
  flex: 1,
  padding: '20px 24px',
  minWidth: 0,
}