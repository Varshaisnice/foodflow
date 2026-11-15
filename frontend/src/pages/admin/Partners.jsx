import { useEffect, useState } from 'react'
import { deliveriesApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { Alert, PageHeader, Spinner, Toggle } from '../../components/ui'

export default function Partners() {
  const [list, setList] = useState(null)
  const [error, setError] = useState('')
  const load = () => deliveriesApi.adminPartners().then(setList).catch((e) => setError(errorMessage(e)))
  useEffect(() => { load() }, [])

  const setActive = async (p, active) => {
    try { await deliveriesApi.setPartnerActive(p.id, active); load() } catch (e) { setError(errorMessage(e)) }
  }

  if (list === null) return error ? <Alert>{error}</Alert> : <Spinner />
  return (
    <div>
      <PageHeader title="Delivery partners" subtitle="Profiles and availability from the Delivery Service" />
      <Alert onClose={() => setError('')}>{error}</Alert>
      <div className="card overflow-x-auto">
        <table className="w-full">
          <thead className="border-b border-ink-100"><tr><th className="table-head">Partner</th><th className="table-head">Vehicle</th><th className="table-head">Status</th><th className="table-head">Deliveries</th><th className="table-head">Active</th></tr></thead>
          <tbody className="divide-y divide-ink-100">
            {list.map((p) => (
              <tr key={p.id}>
                <td className="table-cell"><div className="font-semibold">{p.name}</div><div className="text-xs text-ink-500">user #{p.user_id} {p.phone && `· ${p.phone}`}</div></td>
                <td className="table-cell">{p.vehicle_type} {p.vehicle_number && <span className="text-ink-500">· {p.vehicle_number}</span>}</td>
                <td className="table-cell">{p.current_delivery_id ? <span className="chip bg-brand-100 text-brand-800">On delivery</span> : p.is_available ? <span className="chip bg-emerald-100 text-emerald-800">Online</span> : <span className="chip bg-ink-100 text-ink-500">Offline</span>}</td>
                <td className="table-cell">{p.total_deliveries}</td>
                <td className="table-cell"><Toggle checked={p.is_active} onChange={(v) => setActive(p, v)} /></td>
              </tr>
            ))}
            {list.length === 0 && <tr><td className="table-cell text-ink-500" colSpan={5}>No delivery partners registered yet.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}
