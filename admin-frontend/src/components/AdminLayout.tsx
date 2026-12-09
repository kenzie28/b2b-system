import { useEffect, useState } from 'react'
import { App as AntApp } from 'antd'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext.tsx'
import { SchemaProvider } from '../masters/schema.tsx'

const NAV = [
  { label: 'Home', to: '/', end: true },
  { label: 'Orders', to: '/orders' },
  { label: 'Konsinyasi penjualan', to: '/konsinyasi-penjualan' },
  { label: 'Purchase orders', to: '/purchase-orders' },
  { label: 'Putaway', to: '/putaway' },
  { label: 'Supplier', to: '/suppliers' },
  { label: 'Customer', to: '/customers' },
  { label: 'Barang', to: '/barang' },
  { label: 'Stock lokasi', to: '/lokasi-stock' },
  { label: 'Online store', to: '/online-stores' },
]

const SIDEBAR_STORAGE_KEY = 'b2b-sidebar-open'

function readSidebarOpen() {
  try {
    const stored = window.localStorage.getItem(SIDEBAR_STORAGE_KEY)
    if (stored === null) {
      return true
    }
    return stored !== '0'
  } catch {
    return true
  }
}

export default function AdminLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  const [loggingOut, setLoggingOut] = useState(false)
  const [isSidebarOpen, setIsSidebarOpen] = useState(readSidebarOpen)

  useEffect(() => {
    try {
      window.localStorage.setItem(SIDEBAR_STORAGE_KEY, isSidebarOpen ? '1' : '0')
    } catch {
      // Ignore storage failures (private mode, quota, etc.).
    }
  }, [isSidebarOpen])

  const onLogout = async () => {
    setLoggingOut(true)
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch (error: unknown) {
      const detail = error instanceof Error ? error.message : 'Log out failed.'
      message.error(detail)
    } finally {
      setLoggingOut(false)
    }
  }

  const shellClass = ['app-shell', isSidebarOpen ? '' : 'app-shell--sidebar-collapsed']
    .filter(Boolean)
    .join(' ')

  return (
    <div className={shellClass}>
      <aside
        id="app-sidebar"
        className={`app-sidebar${isSidebarOpen ? '' : ' app-sidebar--collapsed'}`}
        aria-hidden={!isSidebarOpen}
      >
        <div className="app-sidebar-header">
          <h2 className="app-sidebar-title">B2B System</h2>
        </div>
        <nav className="app-nav">
          <div className="app-nav-group">
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) => `app-nav-item${isActive ? ' active' : ''}`}
              >
                {item.label}
              </NavLink>
            ))}
          </div>
        </nav>
      </aside>
      {isSidebarOpen ? (
        <button
          type="button"
          className="sidebar-backdrop no-print"
          aria-label="Hide navigation menu"
          onClick={() => setIsSidebarOpen(false)}
        />
      ) : null}
      <div className="app-main">
        <header className="app-topbar">
          <div className="topbar-left">
            <button
              type="button"
              className={`sidebar-toggle${isSidebarOpen ? '' : ' sidebar-toggle--show'}`}
              onClick={() => setIsSidebarOpen((current) => !current)}
              aria-expanded={isSidebarOpen}
              aria-controls="app-sidebar"
            >
              <span aria-hidden="true">{isSidebarOpen ? '◀' : '☰'}</span>
              <span>{isSidebarOpen ? 'Hide menu' : 'Show menu'}</span>
            </button>
          </div>
          <div className="topbar-right">
            {user ? (
              <span className="topbar-user">
                {user.nama || user.karyawan_id} ({user.karyawan_id})
              </span>
            ) : null}
            <button type="button" className="topbar-action" onClick={() => navigate('/change-password')}>
              Change password
            </button>
            <button type="button" className="topbar-action" disabled={loggingOut} onClick={onLogout}>
              Log out
            </button>
          </div>
        </header>
        <section className="app-content">
          <SchemaProvider>
            <Outlet />
          </SchemaProvider>
        </section>
      </div>
    </div>
  )
}
