import { useState } from 'react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { notificationsApi } from '../api/api'
import { ROLE_LABEL, useAuth } from '../context/AuthContext'
import { useCart } from '../context/CartContext'
import { usePolling } from './ui'

const NAV = {
  GUEST: [['/restaurants', 'Restaurants']],
  CUSTOMER: [['/restaurants', 'Restaurants'], ['/orders', 'My orders'], ['/profile', 'Profile']],
  RESTAURANT_ADMIN: [['/restaurant', 'Overview', true], ['/restaurant/orders', 'Incoming orders'], ['/restaurant/menu', 'Menu'], ['/restaurant/history', 'History']],
  DELIVERY_PARTNER: [['/delivery', 'Assigned', true], ['/delivery/completed', 'Completed'], ['/delivery/profile', 'Profile']],
  SYSTEM_ADMIN: [['/admin', 'Overview', true], ['/admin/orders', 'Orders'], ['/admin/users', 'Users'], ['/admin/restaurants', 'Restaurants'], ['/admin/partners', 'Delivery partners']],
}

export default function Layout() {
  const { user, isAuthenticated, logout } = useAuth()
  const cart = useCart()
  const navigate = useNavigate()
  const [unread, setUnread] = useState(0)
  const [menuOpen, setMenuOpen] = useState(false)

  usePolling(() => {
    if (isAuthenticated) notificationsApi.unreadCount().then((r) => setUnread(r.unread)).catch(() => {})
  }, 10000, [isAuthenticated])

  const links = NAV[user?.role] || NAV.GUEST
  const linkCls = ({ isActive }) => `rounded-lg px-3 py-2 text-sm font-semibold transition ${isActive ? 'bg-brand-50 text-brand-700' : 'text-ink-700 hover:bg-ink-100'}`

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-40 border-b border-ink-100 bg-white/90 backdrop-blur">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-4 px-4">
          <Link to="/" className="flex items-center gap-2 text-lg font-extrabold tracking-tight">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand-500 text-white">🍲</span>
            Food<span className="-ml-2 text-brand-500">Flow</span>
          </Link>
          {user && user.role !== 'CUSTOMER' && <span className="chip hidden bg-ink-100 text-ink-700 sm:inline-flex">{ROLE_LABEL[user.role]}</span>}

          <nav className="ml-4 hidden items-center gap-1 md:flex">
            {links.map(([to, label, end]) => (
              <NavLink key={to} to={to} end={end} className={linkCls}>{label}</NavLink>
            ))}
          </nav>

          <div className="ml-auto flex items-center gap-2">
            {(!user || user.role === 'CUSTOMER') && (
              <Link to="/cart" className="btn-ghost relative" aria-label="Cart">
                🛒<span className="hidden sm:inline">Cart</span>
                {cart.count > 0 && <span className="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-brand-500 px-1 text-[11px] font-bold text-white">{cart.count}</span>}
              </Link>
            )}
            {isAuthenticated ? (
              <>
                <Link to="/notifications" className="btn-ghost relative" aria-label="Notifications">
                  🔔
                  {unread > 0 && <span className="absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-500 px-1 text-[11px] font-bold text-white">{unread}</span>}
                </Link>
                <div className="hidden text-right text-xs leading-tight lg:block">
                  <div className="font-semibold">{user?.full_name}</div>
                  <div className="text-ink-500">{user?.email}</div>
                </div>
                <button className="btn-secondary btn-sm" onClick={() => { logout(); navigate('/') }}>Log out</button>
              </>
            ) : (
              <>
                <Link to="/login" className="btn-ghost">Log in</Link>
                <Link to="/register" className="btn-primary">Sign up</Link>
              </>
            )}
            <button className="btn-ghost md:hidden" onClick={() => setMenuOpen((o) => !o)} aria-label="Menu">☰</button>
          </div>
        </div>
        {menuOpen && (
          <nav className="flex flex-col gap-1 border-t border-ink-100 px-4 py-2 md:hidden" onClick={() => setMenuOpen(false)}>
            {links.map(([to, label, end]) => <NavLink key={to} to={to} end={end} className={linkCls}>{label}</NavLink>)}
          </nav>
        )}
      </header>
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-8">
        <Outlet />
      </main>
      <footer className="border-t border-ink-100 py-6 text-center text-xs text-ink-500">
        FoodFlow · 7 independent microservices behind an Nginx gateway · RabbitMQ events · Saga-based orders
      </footer>
    </div>
  )
}
