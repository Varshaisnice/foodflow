import { Link, Navigate } from 'react-router-dom'
import { ROLE_HOME, useAuth } from '../context/AuthContext'

const PORTALS = [
  ['🍽️', 'Hungry?', 'Browse restaurants, order and track delivery live.', '/restaurants', 'Order food'],
  ['👨‍🍳', 'Restaurant partners', 'Manage menus, stock and incoming orders.', '/restaurant/login', 'Restaurant login'],
  ['🛵', 'Delivery partners', 'Go online, accept deliveries and earn.', '/delivery/login', 'Partner login'],
  ['🛡️', 'Administrators', 'Monitor the whole platform.', '/admin/login', 'Admin login'],
]

export default function Landing() {
  const { user } = useAuth()
  if (user && user.role !== 'CUSTOMER') return <Navigate to={ROLE_HOME[user.role]} replace />

  return (
    <div className="space-y-12">
      <section className="relative overflow-hidden rounded-3xl bg-ink-900 px-6 py-16 text-white sm:px-12">
        <div className="absolute -right-24 -top-24 h-80 w-80 rounded-full bg-brand-500/40 blur-3xl" />
        <div className="absolute -bottom-32 left-1/3 h-72 w-72 rounded-full bg-amber-400/20 blur-3xl" />
        <div className="relative max-w-2xl">
          <span className="chip bg-white/10 text-brand-200">Hot food · fast delivery</span>
          <h1 className="mt-4 text-4xl font-extrabold leading-tight tracking-tight sm:text-5xl">
            Your city's best kitchens,<br /><span className="text-brand-400">delivered in minutes.</span>
          </h1>
          <p className="mt-4 text-ink-300">
            Pick a restaurant, fill your cart and follow your order from the kitchen to your door.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to="/restaurants" className="btn-primary px-6 py-3 text-base">Browse restaurants</Link>
            {!user && <Link to="/register" className="btn bg-white/10 px-6 py-3 text-base text-white hover:bg-white/20">Create account</Link>}
          </div>
        </div>
      </section>

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {PORTALS.map(([icon, title, text, to, cta]) => (
          <div key={title} className="card flex flex-col p-6">
            <div className="text-3xl">{icon}</div>
            <h3 className="mt-3 font-bold">{title}</h3>
            <p className="mt-1 flex-1 text-sm text-ink-500">{text}</p>
            <Link to={to} className="btn-secondary mt-4">{cta} →</Link>
          </div>
        ))}
      </section>
    </div>
  )
}
