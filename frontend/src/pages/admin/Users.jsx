import { useEffect, useState } from 'react'
import { usersApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { Alert, PageHeader, Spinner, Toggle, fmtDate } from '../../components/ui'
import { ROLE_LABEL, useAuth } from '../../context/AuthContext'

const TABS = [['', 'All'], ['CUSTOMER', 'Customers'], ['RESTAURANT_ADMIN', 'Restaurant admins'], ['DELIVERY_PARTNER', 'Delivery partners'], ['SYSTEM_ADMIN', 'Admins']]

export default function Users() {
  const { user: me } = useAuth()
  const [role, setRole] = useState('CUSTOMER')
  const [search, setSearch] = useState('')
  const [users, setUsers] = useState(null)
  const [error, setError] = useState('')

  const load = () => usersApi.list({ role: role || undefined, search: search || undefined }).then(setUsers).catch((e) => setError(errorMessage(e)))
  useEffect(() => { const t = setTimeout(load, 200); return () => clearTimeout(t) }, [role, search])

  const toggle = async (u, active) => {
    try { await usersApi.setStatus(u.id, active); load() } catch (e) { setError(errorMessage(e)) }
  }

  return (
    <div>
      <PageHeader title="User management" subtitle="Accounts stored in the Authentication Service (user_db)" />
      <Alert onClose={() => setError('')}>{error}</Alert>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {TABS.map(([r, label]) => <button key={r} onClick={() => setRole(r)} className={`chip px-3 py-1.5 text-sm ${role === r ? 'bg-ink-900 text-white' : 'bg-white ring-1 ring-ink-100'}`}>{label}</button>)}
        <input className="input ml-auto w-64" placeholder="Search name or email" value={search} onChange={(e) => setSearch(e.target.value)} />
      </div>
      {users === null ? <Spinner /> : (
        <div className="card overflow-x-auto">
          <table className="w-full">
            <thead className="border-b border-ink-100"><tr><th className="table-head">Name</th><th className="table-head">Email</th><th className="table-head">Role</th><th className="table-head">Joined</th><th className="table-head">Active</th></tr></thead>
            <tbody className="divide-y divide-ink-100">
              {users.map((u) => (
                <tr key={u.id}>
                  <td className="table-cell font-semibold">{u.full_name}</td>
                  <td className="table-cell text-ink-500">{u.email}</td>
                  <td className="table-cell">{ROLE_LABEL[u.role]}</td>
                  <td className="table-cell text-ink-500">{fmtDate(u.created_at)}</td>
                  <td className="table-cell"><Toggle checked={u.is_active} disabled={u.id === me.id} onChange={(v) => toggle(u, v)} /></td>
                </tr>
              ))}
              {users.length === 0 && <tr><td className="table-cell text-ink-500" colSpan={5}>No users found.</td></tr>}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
