import { useState } from 'react'
import { deliveriesApi, ordersApi, paymentsApi, restaurantsApi, usersApi } from '../../api/api'
import { StatusBadge } from '../../components/OrderStatus'
import { PageHeader, Stat, inr, usePolling } from '../../components/ui'

// Each widget loads from a different microservice; one failing service only blanks its own widget.
const SOURCES = {
  users: usersApi.stats,
  restaurants: restaurantsApi.adminStats,
  orders: ordersApi.adminStats,
  payments: paymentsApi.adminStats,
  deliveries: deliveriesApi.adminStats,
}

export default function Overview() {
  const [data, setData] = useState({})
  const [down, setDown] = useState({})

  usePolling(() => {
    Object.entries(SOURCES).forEach(([key, fn]) =>
      fn().then((d) => { setData((s) => ({ ...s, [key]: d })); setDown((s) => ({ ...s, [key]: false })) })
        .catch(() => setDown((s) => ({ ...s, [key]: true }))))
  }, 10000)

  const { users, restaurants, orders, payments, deliveries } = data
  const max = Math.max(1, ...Object.values(orders?.by_status || {}))

  return (
    <div>
      <PageHeader title="Platform overview" subtitle="Live statistics aggregated from five independent services" />
      <div className="mb-6 flex flex-wrap gap-2">
        {Object.keys(SOURCES).map((k) => (
          <span key={k} className={`chip ${down[k] ? 'bg-red-100 text-red-700' : data[k] ? 'bg-emerald-100 text-emerald-800' : 'bg-ink-100 text-ink-500'}`}>
            {k}-service {down[k] ? 'unavailable' : data[k] ? 'healthy' : '…'}
          </span>
        ))}
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Users" value={users?.total ?? '—'} hint={users ? `${users.by_role.CUSTOMER || 0} customers · ${users.by_role.RESTAURANT_ADMIN || 0} restaurant admins` : ''} />
        <Stat label="Restaurants" value={restaurants?.total ?? '—'} hint={restaurants ? `${restaurants.open} open now · ${restaurants.menu_items} dishes` : ''} />
        <Stat label="Orders" value={orders?.total_orders ?? '—'} hint={orders ? `${orders.orders_today} today · ${orders.active_orders} active` : ''} accent="text-brand-600" />
        <Stat label="Delivered GMV" value={orders ? inr(orders.gross_merchandise_value) : '—'} />
        <Stat label="Payments collected" value={payments ? inr(payments.amount_collected) : '—'} hint={payments ? `${inr(payments.amount_refunded)} refunded` : ''} />
        <Stat label="Delivery partners" value={deliveries?.partners ?? '—'} hint={deliveries ? `${deliveries.online} online · ${deliveries.busy} on a delivery` : ''} />
        <Stat label="Failed payments" value={payments?.by_status?.FAILED ?? (payments ? 0 : '—')} />
        <Stat label="Pending assignment" value={deliveries?.by_status?.PENDING_ASSIGNMENT ?? (deliveries ? 0 : '—')} />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div className="card p-5">
          <h2 className="mb-4 font-bold">Orders by status</h2>
          {orders ? Object.entries(orders.by_status).sort((a, b) => b[1] - a[1]).map(([status, n]) => (
            <div key={status} className="mb-2 flex items-center gap-3">
              <div className="w-36"><StatusBadge status={status} /></div>
              <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-ink-100"><div className="h-full rounded-full bg-brand-500" style={{ width: `${(n / max) * 100}%` }} /></div>
              <div className="w-8 text-right text-sm font-semibold">{n}</div>
            </div>
          )) : <p className="text-sm text-ink-500">Order service unavailable</p>}
        </div>
        <div className="card p-5">
          <h2 className="mb-4 font-bold">Order Service circuit breakers</h2>
          <p className="mb-3 text-sm text-ink-500">State of synchronous dependencies. OPEN means calls fail fast while the service recovers.</p>
          {orders ? Object.entries(orders.circuit_breakers).map(([svc, state]) => (
            <div key={svc} className="flex items-center justify-between border-b border-ink-100 py-2 text-sm last:border-0">
              <span className="font-mono">{svc}</span>
              <span className={`chip ${state === 'CLOSED' ? 'bg-emerald-100 text-emerald-800' : state === 'OPEN' ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-800'}`}>{state}</span>
            </div>
          )) : <p className="text-sm text-ink-500">Order service unavailable</p>}
          {payments && <div className="mt-4 text-sm text-ink-500">Payment methods: {Object.entries(payments.by_method).map(([m, n]) => `${m} ${n}`).join(' · ') || '—'}</div>}
        </div>
      </div>
    </div>
  )
}
