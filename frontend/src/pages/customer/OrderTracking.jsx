import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { deliveriesApi, ordersApi, paymentsApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { OrderTimeline, StatusBadge, statusLabel } from '../../components/OrderStatus'
import { Alert, Spinner, fmtDate, inr, usePolling } from '../../components/ui'

const CANCELLABLE = ['CREATED', 'PAYMENT_PENDING', 'PAYMENT_FAILED', 'CONFIRMED']

export default function OrderTracking() {
  const { id } = useParams()
  const [order, setOrder] = useState(null)
  const [payments, setPayments] = useState([])
  const [delivery, setDelivery] = useState(null)
  const [error, setError] = useState('')
  const [rating, setRating] = useState(5)
  const [review, setReview] = useState('')

  const load = () => {
    ordersApi.get(id).then(setOrder).catch((e) => setError(errorMessage(e)))
    paymentsApi.forOrder(id).then(setPayments).catch(() => {})
    deliveriesApi.forOrder(id).then(setDelivery).catch(() => setDelivery(null))
  }
  usePolling(load, 4000, [id])

  if (!order) return error ? <Alert>{error}</Alert> : <Spinner />

  const cancel = async () => {
    if (!window.confirm('Cancel this order? Paid amounts are refunded automatically.')) return
    try { setOrder(await ordersApi.cancel(id, 'Cancelled by customer')) } catch (e) { setError(errorMessage(e)) }
  }
  const submitReview = async (e) => {
    e.preventDefault()
    try { setOrder(await ordersApi.review(id, rating, review || null)) } catch (err) { setError(errorMessage(err)) }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link to="/orders" className="text-sm text-ink-500 hover:text-ink-900">← All orders</Link>
          <h1 className="text-2xl font-extrabold">Order #{order.id}</h1>
          <p className="text-sm text-ink-500">{order.restaurant_name} · {fmtDate(order.created_at)}</p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status={order.status} />
          {['PAYMENT_PENDING', 'PAYMENT_FAILED'].includes(order.status) && <Link to={`/orders/${id}/pay`} className="btn-primary btn-sm">Pay now</Link>}
          {CANCELLABLE.includes(order.status) && <button className="btn-danger btn-sm" onClick={cancel}>Cancel</button>}
        </div>
      </div>
      <Alert onClose={() => setError('')}>{error}</Alert>

      <div className="card p-6">
        <OrderTimeline status={order.status} />
        {order.cancel_reason && <p className="mt-4 text-sm text-ink-700">Reason: {order.cancel_reason}</p>}
        {order.payment_status === 'REFUNDED' && <Alert kind="success">Your payment of {inr(order.total_amount)} has been refunded.</Alert>}
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <div className="card p-5">
          <h2 className="mb-3 font-bold">Items</h2>
          <ul className="space-y-2 text-sm">
            {order.items.map((i) => <li key={i.menu_item_id} className="flex justify-between"><span>{i.quantity} × {i.name}</span><span>{inr(i.line_total)}</span></li>)}
          </ul>
          <div className="mt-3 space-y-1 border-t border-ink-100 pt-3 text-sm">
            <div className="flex justify-between"><span>Subtotal</span><span>{inr(order.subtotal)}</span></div>
            <div className="flex justify-between"><span>Delivery fee</span><span>{inr(order.delivery_fee)}</span></div>
            <div className="flex justify-between"><span>Tax</span><span>{inr(order.tax)}</span></div>
            <div className="flex justify-between pt-1 font-bold"><span>Total</span><span>{inr(order.total_amount)}</span></div>
          </div>
          <p className="mt-4 text-sm text-ink-500">📍 {order.delivery_address}</p>
        </div>

        <div className="space-y-6">
          <div className="card p-5">
            <h2 className="mb-3 font-bold">Payment</h2>
            <div className="flex items-center justify-between text-sm"><span>{order.payment_method || '—'}</span><StatusBadge status={order.payment_status} /></div>
            {payments.map((p) => (
              <div key={p.id} className="mt-2 rounded-lg bg-ink-50 px-3 py-2 text-xs text-ink-700">
                <div className="flex justify-between"><span className="font-mono">{p.transaction_id}</span><StatusBadge status={p.status} /></div>
                {p.failure_reason && <div className="mt-1 text-red-700">{p.failure_reason}</div>}
                {p.refunds.map((r) => <div key={r.refund_ref} className="mt-1">Refund {r.refund_ref} · {inr(r.amount)} · {r.status}</div>)}
              </div>
            ))}
          </div>
          <div className="card p-5">
            <h2 className="mb-3 font-bold">Delivery</h2>
            {delivery ? (
              <div className="text-sm">
                <div className="flex items-center justify-between"><span>{delivery.partner_name ? `🛵 ${delivery.partner_name}` : 'Finding a delivery partner…'}</span><StatusBadge status={delivery.status} /></div>
                {delivery.partner_phone && <p className="mt-1 text-ink-500">{delivery.partner_phone}</p>}
              </div>
            ) : <p className="text-sm text-ink-500">A partner is assigned once the restaurant accepts your order.</p>}
          </div>
        </div>
      </div>

      {order.status === 'DELIVERED' && (
        <div className="card p-5">
          <h2 className="mb-3 font-bold">Rate your order</h2>
          {order.rating ? <p className="text-sm">You rated this order {'★'.repeat(order.rating)}{order.review && ` — “${order.review}”`}</p> : (
            <form onSubmit={submitReview} className="space-y-3">
              <div className="flex gap-1 text-3xl">
                {[1, 2, 3, 4, 5].map((n) => <button type="button" key={n} onClick={() => setRating(n)} className={n <= rating ? 'text-amber-400' : 'text-ink-300'}>★</button>)}
              </div>
              <textarea className="input" rows={2} placeholder="Tell others about the food (optional)" value={review} onChange={(e) => setReview(e.target.value)} />
              <button className="btn-primary">Submit review</button>
            </form>
          )}
        </div>
      )}

      <div className="card p-5">
        <h2 className="mb-3 font-bold">Status history</h2>
        <ol className="space-y-2 text-sm">
          {order.history.map((h, i) => (
            <li key={i} className="flex gap-3">
              <span className="w-40 shrink-0 text-ink-500">{fmtDate(h.created_at)}</span>
              <span><b>{statusLabel(h.to_status)}</b> <span className="text-ink-500">by {h.actor_role.toLowerCase().replace('_', ' ')}{h.note ? ` — ${h.note}` : ''}</span></span>
            </li>
          ))}
        </ol>
      </div>
    </div>
  )
}
