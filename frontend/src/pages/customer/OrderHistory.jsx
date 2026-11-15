import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ordersApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { StatusBadge } from '../../components/OrderStatus'
import { Alert, Empty, PageHeader, Spinner, fmtDate, inr } from '../../components/ui'

export default function OrderHistory() {
  const [orders, setOrders] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => { ordersApi.my().then(setOrders).catch((e) => { setError(errorMessage(e)); setOrders([]) }) }, [])

  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader title="My orders" subtitle="Your complete order history" />
      <Alert>{error}</Alert>
      {orders === null ? <Spinner /> : orders.length === 0 ? (
        <Empty icon="🧾" title="No orders yet"><Link to="/restaurants" className="btn-primary mt-4">Order something tasty</Link></Empty>
      ) : (
        <div className="space-y-3">
          {orders.map((o) => (
            <Link key={o.id} to={`/orders/${o.id}`} className="card flex flex-wrap items-center gap-4 p-4 transition hover:shadow-lg">
              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-brand-50 text-xl">🍱</div>
              <div className="min-w-0 flex-1">
                <div className="font-semibold">{o.restaurant_name} <span className="text-ink-500">· #{o.id}</span></div>
                <div className="truncate text-sm text-ink-500">{o.items.map((i) => `${i.quantity}× ${i.name}`).join(', ')}</div>
                <div className="text-xs text-ink-500">{fmtDate(o.created_at)}{o.rating ? ` · ${'★'.repeat(o.rating)}` : ''}</div>
              </div>
              <div className="text-right">
                <div className="font-bold">{inr(o.total_amount)}</div>
                <StatusBadge status={o.status} />
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
