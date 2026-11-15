import { useEffect, useState } from 'react'
import { restaurantsApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { Alert, PageHeader, Spinner, Toggle, inr } from '../../components/ui'

export default function Restaurants() {
  const [list, setList] = useState(null)
  const [error, setError] = useState('')
  const load = () => restaurantsApi.adminAll().then(setList).catch((e) => setError(errorMessage(e)))
  useEffect(() => { load() }, [])

  const setActive = async (r, active) => {
    try { await restaurantsApi.setActive(r.id, active); load() } catch (e) { setError(errorMessage(e)) }
  }

  if (list === null) return error ? <Alert>{error}</Alert> : <Spinner />
  return (
    <div>
      <PageHeader title="Restaurant management" subtitle="Deactivated restaurants are hidden from customers" />
      <Alert onClose={() => setError('')}>{error}</Alert>
      <div className="card overflow-x-auto">
        <table className="w-full">
          <thead className="border-b border-ink-100"><tr><th className="table-head">Restaurant</th><th className="table-head">Cuisine</th><th className="table-head">Owner ID</th><th className="table-head">Fee</th><th className="table-head">Rating</th><th className="table-head">Open</th><th className="table-head">Active</th></tr></thead>
          <tbody className="divide-y divide-ink-100">
            {list.map((r) => (
              <tr key={r.id}>
                <td className="table-cell"><div className="font-semibold">{r.name}</div><div className="text-xs text-ink-500">{r.address}, {r.city}</div></td>
                <td className="table-cell">{r.cuisine}</td>
                <td className="table-cell font-mono text-ink-500">{r.owner_id}</td>
                <td className="table-cell">{inr(r.delivery_fee)}</td>
                <td className="table-cell">{r.rating_count ? `★ ${Number(r.rating_avg).toFixed(1)} (${r.rating_count})` : '—'}</td>
                <td className="table-cell">{r.is_open ? '🟢' : '⚪'}</td>
                <td className="table-cell"><Toggle checked={r.is_active} onChange={(v) => setActive(r, v)} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
