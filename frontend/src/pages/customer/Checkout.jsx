import { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { ordersApi, usersApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { Alert, PageHeader, inr } from '../../components/ui'
import { useCart } from '../../context/CartContext'

const formatAddress = (a) => [a.line1, a.line2, a.landmark, a.city, a.state, a.postal_code].filter(Boolean).join(', ')

export default function Checkout() {
  const cart = useCart()
  const navigate = useNavigate()
  const [addresses, setAddresses] = useState([])
  const [selected, setSelected] = useState('new')
  const [custom, setCustom] = useState('')
  const [notes, setNotes] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    usersApi.addresses().then((list) => {
      setAddresses(list)
      if (list.length) setSelected(String(list[0].id))
    }).catch(() => {})
  }, [])

  if (cart.count === 0) return <Navigate to="/cart" replace />

  const address = selected === 'new' ? custom : formatAddress(addresses.find((a) => String(a.id) === selected) || {})
  const fee = cart.restaurant.delivery_fee

  const placeOrder = async () => {
    setBusy(true)
    setError('')
    try {
      const order = await ordersApi.create({
        restaurant_id: cart.restaurant.id,
        items: cart.lines.map((l) => ({ menu_item_id: l.item.id, quantity: l.quantity })),
        delivery_address: address,
        special_instructions: notes || null,
      })
      cart.clear()
      navigate(`/orders/${order.id}/pay`, { replace: true })
    } catch (e) {
      const d = e.response?.data?.detail
      if (d?.shortages) {
        const names = d.shortages.map((s) => {
          const line = cart.lines.find((l) => l.item.id === s.menu_item_id)
          return `${line?.item.name || 'Item'} (only ${s.available} left)`
        })
        setError(`Some items are out of stock: ${names.join(', ')}. Please update your cart.`)
      } else {
        setError(errorMessage(e, 'Could not place the order'))
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto grid max-w-5xl gap-6 lg:grid-cols-[1fr_340px]">
      <div>
        <PageHeader title="Checkout" subtitle={`Ordering from ${cart.restaurant.name}`} />
        <Alert>{error}</Alert>
        <div className="card p-5">
          <h2 className="mb-3 font-bold">Delivery address</h2>
          <div className="space-y-2">
            {addresses.map((a) => (
              <label key={a.id} className={`flex cursor-pointer gap-3 rounded-xl border-2 p-3 ${selected === String(a.id) ? 'border-brand-500 bg-brand-50' : 'border-ink-100'}`}>
                <input type="radio" className="mt-1 accent-brand-500" checked={selected === String(a.id)} onChange={() => setSelected(String(a.id))} />
                <div><div className="text-sm font-semibold">{a.label}</div><div className="text-sm text-ink-700">{formatAddress(a)}</div></div>
              </label>
            ))}
            <label className={`flex cursor-pointer gap-3 rounded-xl border-2 p-3 ${selected === 'new' ? 'border-brand-500 bg-brand-50' : 'border-ink-100'}`}>
              <input type="radio" className="mt-1 accent-brand-500" checked={selected === 'new'} onChange={() => setSelected('new')} />
              <div className="flex-1">
                <div className="text-sm font-semibold">Deliver somewhere else</div>
                {selected === 'new' && <textarea className="input mt-2" rows={2} placeholder="Flat, street, area, city, PIN" value={custom} onChange={(e) => setCustom(e.target.value)} />}
              </div>
            </label>
          </div>
          <p className="mt-2 text-xs text-ink-500">Manage saved addresses in your <Link to="/profile" className="text-brand-600">profile</Link>.</p>
        </div>
        <div className="card mt-4 p-5">
          <label className="label">Instructions for the restaurant (optional)</label>
          <input className="input" maxLength={500} placeholder="Less spicy, no onions…" value={notes} onChange={(e) => setNotes(e.target.value)} />
        </div>
      </div>
      <aside className="lg:pt-16">
        <div className="card p-5">
          <h2 className="font-bold">Order summary</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {cart.lines.map((l) => <li key={l.item.id} className="flex justify-between"><span>{l.quantity} × {l.item.name}</span><span>{inr(l.item.price * l.quantity)}</span></li>)}
          </ul>
          <div className="mt-3 space-y-1 border-t border-ink-100 pt-3 text-sm">
            <div className="flex justify-between"><span>Subtotal</span><span>{inr(cart.subtotal)}</span></div>
            <div className="flex justify-between"><span>Delivery</span><span>{inr(fee)}</span></div>
            <div className="flex justify-between text-ink-500"><span>GST (5%)</span><span>{inr(cart.subtotal * 0.05)}</span></div>
            <div className="flex justify-between pt-2 text-base font-bold"><span>Total</span><span>{inr(cart.subtotal * 1.05 + fee)}</span></div>
          </div>
          <button className="btn-primary mt-4 w-full py-3" disabled={busy || address.trim().length < 5} onClick={placeOrder}>
            {busy ? 'Reserving your items…' : 'Place order & pay'}
          </button>
          <p className="mt-2 text-center text-xs text-ink-500">Final amount is calculated by the Order Service.</p>
        </div>
      </aside>
    </div>
  )
}
