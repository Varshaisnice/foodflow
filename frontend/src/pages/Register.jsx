import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { authApi } from '../api/api'
import { errorMessage } from '../api/client'
import { Alert } from '../components/ui'
import { ROLE_HOME, useAuth } from '../context/AuthContext'

const ROLES = [
  ['CUSTOMER', '🍽️', 'Order food'],
  ['RESTAURANT_ADMIN', '👨‍🍳', 'Run a restaurant'],
  ['DELIVERY_PARTNER', '🛵', 'Deliver orders'],
]

export default function Register() {
  const [params] = useSearchParams()
  const { login } = useAuth()
  const navigate = useNavigate()
  const [form, setForm] = useState({ full_name: '', email: '', phone: '', password: '', role: params.get('role') || 'CUSTOMER' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await authApi.register({ ...form, phone: form.phone || null })
      const user = await login(form.email, form.password)
      navigate(ROLE_HOME[user.role], { replace: true })
    } catch (err) {
      setError(errorMessage(err, 'Registration failed'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-lg">
      <div className="card p-8">
        <h1 className="text-2xl font-extrabold">Create your account</h1>
        <p className="mb-6 text-sm text-ink-500">Choose how you'll use FoodFlow</p>
        <Alert>{error}</Alert>
        <form onSubmit={submit} className="space-y-4">
          <div className="grid grid-cols-3 gap-2">
            {ROLES.map(([role, icon, label]) => (
              <button type="button" key={role} onClick={() => setForm({ ...form, role })}
                className={`rounded-xl border-2 p-3 text-center text-sm font-semibold transition ${form.role === role ? 'border-brand-500 bg-brand-50' : 'border-ink-100 hover:border-ink-300'}`}>
                <div className="text-2xl">{icon}</div>{label}
              </button>
            ))}
          </div>
          <div><label className="label">Full name</label><input className="input" required minLength={2} value={form.full_name} onChange={set('full_name')} /></div>
          <div><label className="label">Email</label><input className="input" type="email" required value={form.email} onChange={set('email')} /></div>
          <div><label className="label">Phone (optional)</label><input className="input" value={form.phone} onChange={set('phone')} placeholder="+91 98xxxxxxx" /></div>
          <div><label className="label">Password</label><input className="input" type="password" required minLength={8} value={form.password} onChange={set('password')} /><p className="mt-1 text-xs text-ink-500">At least 8 characters.</p></div>
          <button className="btn-primary w-full" disabled={busy}>{busy ? 'Creating account…' : 'Create account'}</button>
        </form>
        <p className="mt-6 text-center text-sm text-ink-500">Already registered? <Link className="font-semibold text-brand-600" to="/login">Log in</Link></p>
      </div>
    </div>
  )
}
