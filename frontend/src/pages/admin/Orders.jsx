import { useState } from 'react'
import { ordersApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { StatusBadge } from '../../components/OrderStatus'
import { Alert, PageHeader, Spinner, fmtDate, inr, usePolling } from '../../components/ui'

const FILTERS = ['', 'PAYMENT_PENDING', 'CONFIRMED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'PAYMENT_FAILED', 'REJECTED', 'CANCELLED']
const ADMIN_CANCELLABLE = ['CREATED', 'PAYMENT_PENDING', 'PAYMENT_FAILED', 'CONFIRMED', 'ACCEPTED', 'PREPARING']

export default function Orders() {
  const [filter, setFilter] = useState('')
  const [orders, setOrders] = useState(null)
  const [error, setError] = useState('')

  const load = () => ordersApi.adminAll(filter || undefined).then(setOrders).catch((e) => setError(errorMessage(e)))
  usePolling(load, 8000, [filter])

  const cancel = async (o) => {
    const reason = window.prompt(`Cancel order #${o.id}? Reason:`, 'Cancelled by support')
    if (reason === null) return
    try { await ordersApi.cancel(o.id, reason); load() } catch (e) { setError(errorMessage(e)) }
  }

  return (
    <div>
      <PageHeader title="Order monitoring" subtitle="All orders across restaurants · auto-refresh" />
      <Alert onClose={() => setError('')}>{error}</Alert>
      <div className="mb-4 flex flex-wrap gap-2">
        {FILTERS.map((f) => <button key={f || 'all'} onClick={() => setFilter(f)} className={`chip px-3 py-1.5 text-sm ${filter === f ? 'bg-ink-900 text-white' : 'bg-white ring-1 ring-ink-100'}`}>{f ? f.replaceAll('_', ' ').toLowerCase() : 'all'}</button>)}
      </div>
      {orders === null ? <Spinner /> : (
        <div className="card overflow-x-auto">
          <table className="w-full">
            <thead className="border-b border-ink-100"><tr>
              <th className="table-head">Order</th><th className="table-head">Customer</th><th className="table-head">Restaurant</th><th className="table-head">Total</th>
              <th className="table-head">Payment</th><th className="table-head">Status</th><th className="table-head">Rider</th><th className="table-head">Placed</th><th className="table-head" />
            </tr></thead>
            <tbody className="divide-y divide-ink-100">
              {orders.map((o) => (
                <tr key={o.id}>
                  <td className="table-cell font-semibold">#{o.id}</td>
                  <td className="table-cell">{o.customer_name}</td>
                  <td className="table-cell">{o.restaurant_name}</td>
                  <td className="table-cell">{inr(o.total_amount)}</td>
                  <td className="table-cell"><div className="text-xs text-ink-500">{o.payment_method || '—'}</div><StatusBadge status={o.payment_status} /></td>
                  <td className="table-cell"><StatusBadge status={o.status} /></td>
                  <td className="table-cell text-ink-500">{o.delivery_partner_name || '—'}</td>
                  <td className="table-cell text-ink-500">{fmtDate(o.created_at)}</td>
                  <td className="table-cell">{ADMIN_CANCELLABLE.includes(o.status) && <button className="btn-danger btn-sm" onClick={() => cancel(o)}>Cancel</button>}</td>
                </tr>
              ))}
              {orders.length === 0 && <tr><td className="table-cell text-ink-500" colSpan={9}>No orders.</td></tr>}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
