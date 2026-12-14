/**
 * Боковое меню навигации.
 *
 * NavLink вместо Link — не опечатка. В отличие от Link, NavLink умеет
 * добавлять стиль, когда текущий маршрут совпадает с его path, поэтому
 * подсветка активной страницы работает без ручной логики.
 *
 * end={page.path === '/'} обязательно для корневого маршрута: без этого
 * флага «Дашборд» подсвечивался бы на всех страницах, потому что путь '/'
 * является префиксом любого другого.
 */
import { NavLink } from 'react-router-dom'
import type { CSSProperties } from 'react'

interface SidebarProps {
  /** Страницы для меню. Приходит из константы PAGES в App.tsx. */
  pages: { name: string; path: string }[]
}

export function Sidebar({ pages }: SidebarProps) {
  return (
    <nav style={navStyle}>
      <div style={{ marginBottom: 20, fontSize: 20 }}>🛡️ Infra-Sentinel</div>
      <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
        {pages.map((page) => (
          <li key={page.path} style={{ marginBottom: 4 }}>
            <NavLink
              to={page.path}
              end={page.path === '/'}
              style={({ isActive }) => ({
                ...linkStyle,
                ...(isActive ? activeLinkStyle : {}),
              })}
            >
              {page.name}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}

const navStyle: CSSProperties = {
  width: 240,
  flexShrink: 0,
  background: '#f8f9fa',
  borderRight: '1px solid #e3e6e8',
  padding: 20,
  boxSizing: 'border-box',
}

const linkStyle: CSSProperties = {
  display: 'block',
  padding: '8px 12px',
  color: '#555',
  textDecoration: 'none',
  borderRadius: 4,
  fontSize: 14,
}

const activeLinkStyle: CSSProperties = {
  background: '#fff',
  color: '#0052cc',
  fontWeight: 600,
}