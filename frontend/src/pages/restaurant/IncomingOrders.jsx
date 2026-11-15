import { useState } from 'react'
import { ordersApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { StatusBadge } from '../../components/OrderStatus'
import { Alert, Empty, Modal, PageHeader, Spinner, inr, timeAgo, usePolling } from '../../components/ui'

const COLUMNS = [
  ['CONFIRMED', 'New', '📥'],
  ['ACCEPTED', 'Accepted', '👍'],
  ['PREPARING', 'Preparing', '🔥'],
  ['READY_FOR_PICKUP', 'Ready for pickup', '🛍️'],
]
const NEXT = { ACCEPTED: ['PREPARING', 'Start preparing'], PREPARING: ['READY_FOR_PICKUP', 'Mark ready'] }

export default function IncomingOrders() {
  const [orders, setOrders] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(null)
  const [rejecting, setRejecting] = useState(null)
  const [reason, setReason] = useState('')

  const load = () => ordersApi.incoming('active').then(setOrders).catch((e) => setError(errorMessage(e)))
  usePolling(load, 5000)

  const act = async (order, status, note) => {
    setBusy(order.id)
    setError('')
    try { await ordersApi.updateStatus(order.id, status, note); await load() } catch (e) { setError(errorMessage(e)) } finally { setBusy(null) }
  }

  if (orders === null) return <Spinner />

  return (
    <div>
      <PageHeader title="Incoming orders" subtitle="Live board · refreshes every 5 seconds" />
      <Alert onClose={() => setError('')}>{error}</Alert>
      {orders.length === 0 ? <Empty icon="📭" title="No active orders">New paid orders appear here automatically.</Empty> : (
        <div className="grid gap-4 lg:grid-cols-4">
          {COLUMNS.map(([status, title, icon]) => {
            const col = orders.filter((o) => o.status === status)
            return (
              <div key={status} className="rounded-2xl bg-ink-100/60 p-3">
                <div className="mb-3 flex items-center justify-between px-1 text-sm font-bold">{icon} {title}<span className="chip bg-white">{col.length}</span></div>
                <div className="space-y-3">
                  {col.map((o) => (
                    <div key={o.id} className={`card p-4 ${status === 'CONFIRMED' ? 'ring-2 ring-brand-200' : ''}`}>
                      <div className="flex items-center justify-between"><span className="font-bold">#{o.id}</span><span className="text-xs text-ink-500">{timeAgo(o.created_at)}</span></div>
                      <div className="text-xs text-ink-500">{o.customer_name}</div>
                      <ul className="my-2 space-y-0.5 text-sm">{o.items.map((i) => <li key={i.menu_item_id}><b>{i.quantity}×</b> {i.name}</li>)}</ul>
                      {o.special_instructions && <p className="mb-2 rounded-lg bg-amber-50 px-2 py-1 text-xs text-amber-900">“{o.special_instructions}”</p>}
                      <div className="mb-3 flex items-center justify-between text-sm"><span className="font-semibold">{inr(o.subtotal)}</span><StatusBadge status={o.payment_status} /></div>
                      {status === 'CONFIRMED' && (
                        <div className="grid grid-cols-2 gap-2">
                          <button className="btn-danger btn-sm" disabled={busy === o.id} onClick={() => { setRejecting(o); setReason('') }}>Reject</button>
                          <button className="btn-success btn-sm" disabled={busy === o.id} onClick={() => act(o, 'ACCEPTED')}>Accept</button>
                        </div>
                      )}
                      {NEXT[status] && <button className="btn-primary btn-sm w-full" disabled={busy === o.id} onClick={() => act(o, NEXT[status][0])}>{NEXT[status][1]}</button>}
                      {status === 'READY_FOR_PICKUP' && <p className="text-center text-xs text-ink-500">{o.delivery_partner_name ? `🛵 ${o.delivery_partner_name} is on the way` : 'Waiting for a delivery partner'}</p>}
                    </div>
                  ))}
                </div>
              </div>
            )
          })}
        </div>
      )}
      <Modal open={!!rejecting} title={`Reject order #${rejecting?.id}`} onClose={() => setRejecting(null)}
        footer={<><button className="btn-ghost" onClick={() => setRejecting(null)}>Back</button><button className="btn-danger" onClick={() => { act(rejecting, 'REJECTED', reason || 'Rejected by restaurant'); setRejecting(null) }}>Reject order</button></>}>
        <p className="mb-3 text-sm text-ink-700">The customer is refunded automatically and the stock is returned (saga compensation).</p>
        <label className="label">Reason</label>
        <input className="input" placeholder="e.g. Item unavailable, kitchen closing" value={reason} onChange={(e) => setReason(e.target.value)} />
      </Modal>
    </div>
  )
}
