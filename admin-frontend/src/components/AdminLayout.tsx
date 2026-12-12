import { useEffect, useState } from 'react'
import { App as AntApp } from 'antd'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { ringkasan } from '../gudang/api.ts'
import { useAuth } from '../auth/AuthContext.tsx'
import { SchemaProvider } from '../masters/schema.tsx'

type Badge = 'belum_di_rak_merah' | 'barcode_ganda'

type NavItem = {
  label: string
  to: string
  end?: boolean
  badge?: Badge
  heading?: string
  children?: NavItem[]
  systemAdmin?: boolean
  /** A menu entry that runs an action instead of opening a page. */
  action?: 'logout'
}

const NAV: NavItem[] = [
  { label: 'Home', to: '/', end: true },
  {
    label: 'Penjualan',
    to: '/penjualan',
    children: [
      { label: 'All Orders', to: '/orders' },
      { label: 'Sales Order', to: '/sales-orders' },
      { label: 'Transfer Order', to: '/transfer-orders' },
      { label: 'Online Order', to: '/online-orders' },
      { label: 'Konsinyasi Order', to: '/konsinyasi-orders' },
      { label: 'Konsinyasi Penjualan', to: '/konsinyasi-penjualan' },
      { label: 'Order Ditolak', to: '/order-ditolak' },
    ],
  },
  { label: 'Pembelian', to: '/purchase-orders' },
  { label: 'Pindah Barang', to: '/pindah-barang', heading: 'Gudang' },
  { label: 'Belum Di Rak', to: '/belum-di-rak', badge: 'belum_di_rak_merah' },
  { label: 'Stock Per Lokasi', to: '/stock-per-lokasi' },
  { label: 'Barang Rusak', to: '/barang-rusak' },
  { label: 'Barang Lost', to: '/barang-lost' },
  { label: 'Cetak Barcode', to: '/cetak-barcode' },
  { label: 'Barcode Ganda', to: '/barcode-ganda', badge: 'barcode_ganda' },
  { label: 'Tugas Opname 🔒', to: '/opname/tugas', heading: 'Opname' },
  { label: 'Supplier', to: '/suppliers', heading: 'Master' },
  { label: 'Customer', to: '/customers' },
  { label: 'Barang', to: '/barang' },
  { label: 'Stock Lokasi', to: '/lokasi-stock' },
  { label: 'Konsinyasi Lokasi', to: '/konsinyasi-lokasi' },
  { label: 'Online Store', to: '/online-stores' },
  {
    label: 'Settings',
    to: '/settings',
    heading: 'Account',
    children: [
      { label: 'Change Password', to: '/change-password' },
      { label: 'Log Out', to: '#logout', action: 'logout' },
    ],
  },
  { label: 'System Controls', to: '/system-controls', heading: 'System', systemAdmin: true },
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
  const [badges, setBadges] = useState<Record<Badge, number>>({ belum_di_rak_merah: 0, barcode_ganda: 0 })
  const location = useLocation()
  const [openGroups, setOpenGroups] = useState<Record<string, boolean>>({})

  const isUnder = (path: string) => location.pathname === path || location.pathname.startsWith(`${path}/`)
  const groupActive = (item: NavItem) => (item.children ?? []).some((child) => isUnder(child.to))

  useEffect(() => {
    ringkasan()
      .then(setBadges)
      .catch(() => undefined)
  }, [location.pathname])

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
            {NAV.filter((item) => !item.systemAdmin || user?.is_system_admin).map((item) => (
              <div key={item.to}>
                {item.heading ? <div className="app-nav-heading">{item.heading}</div> : null}
                {item.children ? (
                  (() => {
                    const open = openGroups[item.to] ?? groupActive(item)
                    return (
                      <>
                        <button
                          type="button"
                          className="app-nav-item app-nav-group-toggle"
                          aria-expanded={open}
                          onClick={() => setOpenGroups((current) => ({ ...current, [item.to]: !open }))}
                        >
                          <span>{item.label}</span>
                          <span aria-hidden="true">{open ? '▾' : '▸'}</span>
                        </button>
                        {open ? (
                          <div className="app-nav-children">
                            {item.children.map((child) =>
                              child.action === 'logout' ? (
                                <button
                                  key={child.to}
                                  type="button"
                                  className="app-nav-item app-nav-child app-nav-action"
                                  disabled={loggingOut}
                                  onClick={() => void onLogout()}
                                >
                                  {loggingOut ? 'Logging Out…' : child.label}
                                </button>
                              ) : (
                              <NavLink
                                key={child.to}
                                to={child.to}
                                className={({ isActive }) => `app-nav-item app-nav-child${isActive ? ' active' : ''}`}
                              >
                                {child.label}
                              </NavLink>
                              ),
                            )}
                          </div>
                        ) : null}
                      </>
                    )
                  })()
                ) : (
                  <NavLink
                    to={item.to}
                    end={item.end}
                    className={({ isActive }) => `app-nav-item${isActive ? ' active' : ''}`}
                  >
                    {item.label}
                    {item.badge && badges[item.badge] ? <span className="app-nav-badge">{badges[item.badge]}</span> : null}
                  </NavLink>
                )}
              </div>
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
              <span>{isSidebarOpen ? 'Hide Menu' : 'Show Menu'}</span>
            </button>
          </div>
          <div className="topbar-right">
            {user ? (
              <span className="topbar-user">
                {user.nama || user.karyawan_id} ({user.karyawan_id})
              </span>
            ) : null}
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
