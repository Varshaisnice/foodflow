import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { errorMessage } from '../api/client'
import { Alert } from '../components/ui'
import { ROLE_HOME, ROLE_LABEL, useAuth } from '../context/AuthContext'

const TITLES = {
  RESTAURANT_ADMIN: ['👨‍🍳', 'Restaurant login', 'Manage your menu and incoming orders'],
  DELIVERY_PARTNER: ['🛵', 'Delivery partner login', 'Go online and start delivering'],
  SYSTEM_ADMIN: ['🛡️', 'Admin login', 'Platform administration'],
}

export default function Login({ portal }) {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [form, setForm] = useState({ email: '', password: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [icon, title, subtitle] = TITLES[portal] || ['🍲', 'Welcome back', 'Log in to order and track your food']

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const user = await login(form.email, form.password)
      if (portal && user.role !== portal) {
        setError(`Logged in as ${ROLE_LABEL[user.role]} — taking you to your dashboard.`)
      }
      const next = params.get('next')
      navigate(next && user.role === 'CUSTOMER' ? next : ROLE_HOME[user.role], { replace: true })
    } catch (err) {
      setError(errorMessage(err, 'Login failed'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-md">
      <div className="card p-8">
        <div className="text-4xl">{icon}</div>
        <h1 className="mt-3 text-2xl font-extrabold">{title}</h1>
        <p className="mb-6 text-sm text-ink-500">{subtitle}</p>
        {params.get('expired') && <Alert kind="warning">Your session expired. Please log in again.</Alert>}
        <Alert>{error}</Alert>
        <form onSubmit={submit} className="space-y-4">
          <div>
            <label className="label" htmlFor="email">Email</label>
            <input id="email" type="email" required autoComplete="email" className="input" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          </div>
          <div>
            <label className="label" htmlFor="password">Password</label>
            <input id="password" type="password" required autoComplete="current-password" className="input" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          </div>
          <button className="btn-primary w-full" disabled={busy}>{busy ? 'Signing in…' : 'Log in'}</button>
        </form>
        {portal !== 'SYSTEM_ADMIN' && (
          <p className="mt-6 text-center text-sm text-ink-500">
            New here? <Link className="font-semibold text-brand-600" to={`/register${portal ? `?role=${portal}` : ''}`}>Create an account</Link>
          </p>
        )}
      </div>
      <div className="mt-4 flex justify-center gap-4 text-xs text-ink-500">
        <Link to="/login">Customer</Link>·<Link to="/restaurant/login">Restaurant</Link>·<Link to="/delivery/login">Delivery</Link>·<Link to="/admin/login">Admin</Link>
      </div>
    </div>
  )
}
