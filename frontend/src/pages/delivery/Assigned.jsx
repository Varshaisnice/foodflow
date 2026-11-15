import { useState } from 'react'
import { deliveriesApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { StatusBadge } from '../../components/OrderStatus'
import { Alert, Empty, PageHeader, Spinner, Toggle, inr, timeAgo, usePolling } from '../../components/ui'

const NEXT = {
  ASSIGNED: ['ACCEPTED', 'Accept delivery'],
  ACCEPTED: ['PICKED_UP', 'Mark picked up'],
  PICKED_UP: ['OUT_FOR_DELIVERY', 'Start delivery'],
  OUT_FOR_DELIVERY: ['DELIVERED', 'Mark delivered'],
}

export default function Assigned() {
  const [partner, setPartner] = useState(null)
  const [deliveries, setDeliveries] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = () => {
    deliveriesApi.me().then(setPartner).catch((e) => setError(errorMessage(e)))
    deliveriesApi.assigned().then(setDeliveries).catch(() => setDeliveries([]))
  }
  usePolling(load, 5000)

  const run = async (fn) => {
    setBusy(true)
    setError('')
    try { await fn(); load() } catch (e) { setError(errorMessage(e)) } finally { setBusy(false) }
  }

  if (!partner || deliveries === null) return error ? <Alert>{error}</Alert> : <Spinner />

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title={`Hi, ${partner.name.split(' ')[0]} 👋`} subtitle={`${partner.vehicle_type}${partner.vehicle_number ? ` · ${partner.vehicle_number}` : ''} · ${partner.total_deliveries} deliveries completed`} />
      <Alert onClose={() => setError('')}>{error}</Alert>
      <div className={`card mb-6 flex items-center justify-between p-5 ${partner.is_available ? 'bg-emerald-50' : ''}`}>
        <div>
          <div className="font-bold">{partner.is_available ? 'You are online' : 'You are offline'}</div>
          <div className="text-sm text-ink-500">{partner.is_available ? 'New orders are assigned to you automatically.' : 'Go online to receive delivery assignments.'}</div>
        </div>
        <Toggle checked={partner.is_available} disabled={busy || !partner.is_active} onChange={(v) => run(() => deliveriesApi.setAvailability(v))} label={partner.is_available ? 'Online' : 'Offline'} />
      </div>
      {!partner.is_active && <Alert kind="warning">Your partner account is suspended by an administrator.</Alert>}

      {deliveries.length === 0 ? (
        <Empty icon="🛵" title="No active deliveries">{partner.is_available ? 'Hang tight — the next order will show up here.' : 'Switch online to start receiving orders.'}</Empty>
      ) : deliveries.map((d) => (
        <div key={d.id} className="card mb-4 p-5">
          <div className="mb-3 flex items-center justify-between">
            <div className="font-bold">Order #{d.order_id}</div>
            <StatusBadge status={d.status} />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="rounded-xl bg-ink-50 p-3">
              <div className="text-xs font-semibold uppercase text-ink-500">Pick up</div>
              <div className="font-semibold">{d.restaurant_name}</div>
              <div className="text-sm text-ink-700">{d.pickup_address}</div>
              <div className={`mt-2 text-xs font-semibold ${d.food_ready ? 'text-emerald-700' : 'text-amber-700'}`}>{d.food_ready ? '✓ Food is ready' : '⏳ Being prepared'}</div>
            </div>
            <div className="rounded-xl bg-ink-50 p-3">
              <div className="text-xs font-semibold uppercase text-ink-500">Deliver to</div>
              <div className="text-sm text-ink-700">{d.delivery_address}</div>
              <div className="mt-2 text-xs text-ink-500">{d.payment_method === 'COD' ? `💵 Collect ${inr(d.order_total)} cash` : '✓ Prepaid'}</div>
            </div>
          </div>
          <div className="mt-4 flex items-center justify-between gap-2">
            <span className="text-xs text-ink-500">Assigned {timeAgo(d.assigned_at)}</span>
            <div className="flex gap-2">
              {d.status === 'ASSIGNED' && <button className="btn-ghost" disabled={busy} onClick={() => run(() => deliveriesApi.decline(d.id))}>Decline</button>}
              {NEXT[d.status] && (
                <button className="btn-primary" disabled={busy || (NEXT[d.status][0] === 'PICKED_UP' && !d.food_ready)} onClick={() => run(() => deliveriesApi.updateStatus(d.id, NEXT[d.status][0]))}>
                  {NEXT[d.status][1]}
                </button>
              )}
            </div>
          </div>
        </div>
      ))}
    </div>
  )
}
