import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ordersApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { Alert, PageHeader, Spinner, inr } from '../../components/ui'

const METHODS = [
  ['UPI', '📱', 'UPI'],
  ['CARD', '💳', 'Credit / debit card'],
  ['COD', '💵', 'Cash on delivery'],
]

export default function Payment() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [order, setOrder] = useState(null)
  const [method, setMethod] = useState('UPI')
  const [upi, setUpi] = useState('')
  const [card, setCard] = useState({ number: '', name: '', expiry: '', cvv: '' })
  const [simulateFailure, setSimulateFailure] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => { ordersApi.get(id).then(setOrder).catch((e) => setError(errorMessage(e))) }, [id])

  if (!order) return error ? <Alert>{error}</Alert> : <Spinner />
  if (!['PAYMENT_PENDING', 'PAYMENT_FAILED'].includes(order.status)) {
    return <Alert kind="info">This order does not need payment ({order.status}). <Link className="font-semibold underline" to={`/orders/${id}`}>Track it</Link></Alert>
  }

  const pay = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const digits = card.number.replace(/\D/g, '')
      const result = await ordersApi.pay(id, {
        payment_method: method,
        simulate_failure: simulateFailure,
        upi_id: method === 'UPI' ? upi : null,
        card_last4: method === 'CARD' && digits.length >= 4 ? digits.slice(-4) : null,
      })
      setOrder(result)
      if (result.status === 'CONFIRMED') navigate(`/orders/${id}`, { replace: true })
      else setError('Payment failed — your items were released back to stock. You can try again, it will re-reserve them.')
    } catch (err) {
      setError(errorMessage(err, 'Payment could not be processed'))
    } finally {
      setBusy(false)
    }
  }

  const cancel = async () => {
    if (!window.confirm('Cancel this order?')) return
    await ordersApi.cancel(id, 'Cancelled at payment')
    navigate(`/orders/${id}`)
  }

  return (
    <div className="mx-auto max-w-xl">
      <PageHeader title="Payment" subtitle={`Order #${order.id} · ${order.restaurant_name}`} />
      {order.status === 'PAYMENT_FAILED' && !error && <Alert kind="warning">Your last payment attempt failed. Try again below.</Alert>}
      <Alert>{error}</Alert>
      <form onSubmit={pay} className="card space-y-5 p-6">
        <div className="flex items-baseline justify-between">
          <span className="text-sm text-ink-500">Amount to pay</span>
          <span className="text-3xl font-extrabold">{inr(order.total_amount)}</span>
        </div>
        <div className="grid grid-cols-3 gap-2">
          {METHODS.map(([key, icon, label]) => (
            <button type="button" key={key} onClick={() => setMethod(key)}
              className={`rounded-xl border-2 p-3 text-center text-sm font-semibold ${method === key ? 'border-brand-500 bg-brand-50' : 'border-ink-100 hover:border-ink-300'}`}>
              <div className="text-2xl">{icon}</div>{label}
            </button>
          ))}
        </div>

        {method === 'UPI' && (
          <div>
            <label className="label">UPI ID</label>
            <input className="input" required placeholder="name@bank" value={upi} onChange={(e) => setUpi(e.target.value)} />
            <p className="mt-1 text-xs text-ink-500">Tip: a UPI ID containing “fail” (e.g. fail@upi) is declined.</p>
          </div>
        )}
        {method === 'CARD' && (
          <div className="grid grid-cols-2 gap-3">
            <div className="col-span-2"><label className="label">Card number</label><input className="input" required inputMode="numeric" placeholder="4242 4242 4242 4242" value={card.number} onChange={(e) => setCard({ ...card, number: e.target.value })} /></div>
            <div className="col-span-2"><label className="label">Name on card</label><input className="input" required value={card.name} onChange={(e) => setCard({ ...card, name: e.target.value })} /></div>
            <div><label className="label">Expiry</label><input className="input" required placeholder="MM/YY" value={card.expiry} onChange={(e) => setCard({ ...card, expiry: e.target.value })} /></div>
            <div><label className="label">CVV</label><input className="input" required type="password" maxLength={4} value={card.cvv} onChange={(e) => setCard({ ...card, cvv: e.target.value })} /></div>
            <p className="col-span-2 text-xs text-ink-500">Simulated gateway — only the last 4 digits are sent. Cards ending in 0000 are declined.</p>
          </div>
        )}
        {method === 'COD' && <p className="rounded-xl bg-ink-50 p-3 text-sm text-ink-700">Pay {inr(order.total_amount)} in cash when your order arrives. The order is confirmed immediately.</p>}

        {method !== 'COD' && (
          <label className="flex items-center gap-2 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
            <input type="checkbox" className="accent-amber-600" checked={simulateFailure} onChange={(e) => setSimulateFailure(e.target.checked)} />
            Demo: simulate a declined payment
          </label>
        )}
        <button className="btn-primary w-full py-3 text-base" disabled={busy}>{busy ? 'Processing payment…' : method === 'COD' ? 'Confirm order' : `Pay ${inr(order.total_amount)}`}</button>
        <button type="button" className="btn-ghost w-full" onClick={cancel}>Cancel order</button>
      </form>
    </div>
  )
}
