import { useEffect, useState } from 'react'
import { ordersApi } from '../../api/api'
import { StatusBadge } from '../../components/OrderStatus'
import { Empty, PageHeader, Spinner, fmtDate, inr } from '../../components/ui'

export default function History() {
  const [orders, setOrders] = useState(null)
  useEffect(() => { ordersApi.incoming('completed').then(setOrders).catch(() => setOrders([])) }, [])
  if (orders === null) return <Spinner />
  return (
    <div>
      <PageHeader title="Order history" subtitle="Orders handed over, delivered, rejected or cancelled" />
      {orders.length === 0 ? <Empty icon="🗂️" title="No past orders yet" /> : (
        <div className="card overflow-x-auto">
          <table className="w-full">
            <thead className="border-b border-ink-100"><tr>
              <th className="table-head">Order</th><th className="table-head">Customer</th><th className="table-head">Items</th>
              <th className="table-head">Amount</th><th className="table-head">Status</th><th className="table-head">Rating</th><th className="table-head">Placed</th>
            </tr></thead>
            <tbody className="divide-y divide-ink-100">
              {orders.map((o) => (
                <tr key={o.id}>
                  <td className="table-cell font-semibold">#{o.id}</td>
                  <td className="table-cell">{o.customer_name}</td>
                  <td className="table-cell text-ink-500">{o.items.map((i) => `${i.quantity}× ${i.name}`).join(', ')}</td>
                  <td className="table-cell">{inr(o.subtotal)}</td>
                  <td className="table-cell"><StatusBadge status={o.status} /></td>
                  <td className="table-cell">{o.rating ? '★'.repeat(o.rating) : '—'}</td>
                  <td className="table-cell text-ink-500">{fmtDate(o.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
