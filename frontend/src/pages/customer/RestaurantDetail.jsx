import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { inventoryApi, restaurantsApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { Alert, Empty, Spinner, VegMark, inr } from '../../components/ui'
import { useAuth } from '../../context/AuthContext'
import { useCart } from '../../context/CartContext'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

export default function RestaurantDetail() {
  const { id } = useParams()
  const { user } = useAuth()
  const cart = useCart()
  const [restaurant, setRestaurant] = useState(null)
  const [menu, setMenu] = useState([])
  const [stock, setStock] = useState({})
  const [stockError, setStockError] = useState(false)
  const [error, setError] = useState('')
  const [vegOnly, setVegOnly] = useState(false)

  useEffect(() => {
    Promise.all([restaurantsApi.get(id), restaurantsApi.menu(id)])
      .then(([r, m]) => { setRestaurant(r); setMenu(m) })
      .catch((e) => setError(errorMessage(e, 'Could not load restaurant')))
    // Availability comes from a different microservice — the page still works if it is down.
    inventoryApi.forRestaurant(id)
      .then((rows) => setStock(Object.fromEntries(rows.map((s) => [s.menu_item_id, s]))))
      .catch(() => setStockError(true))
  }, [id])

  const grouped = useMemo(() => {
    const g = {}
    menu.filter((m) => !vegOnly || m.is_veg).forEach((m) => { (g[m.category_name || 'Menu'] ||= []).push(m) })
    return Object.entries(g)
  }, [menu, vegOnly])

  if (error) return <Alert>{error}</Alert>
  if (!restaurant) return <Spinner />
  const canOrder = !user || user.role === 'CUSTOMER'
  const hereCount = cart.restaurant?.id === restaurant.id ? cart.count : 0

  return (
    <div className="grid gap-8 lg:grid-cols-[1fr_320px]">
      <div>
        <div className="card mb-6 overflow-hidden">
          {restaurant.image_url && <img src={restaurant.image_url} alt="" className="h-48 w-full object-cover" />}
          <div className="p-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h1 className="text-2xl font-extrabold">{restaurant.name}</h1>
                <p className="text-ink-500">{restaurant.cuisine} · {restaurant.address}, {restaurant.city}</p>
              </div>
              <span className={`chip ${restaurant.is_open ? 'bg-emerald-100 text-emerald-800' : 'bg-ink-100 text-ink-500'}`}>{restaurant.is_open ? 'Open now' : 'Closed'}</span>
            </div>
            {restaurant.description && <p className="mt-3 text-sm text-ink-700">{restaurant.description}</p>}
            <div className="mt-4 flex flex-wrap gap-4 text-sm text-ink-500">
              <span>⏱ ~{restaurant.avg_prep_minutes} min</span>
              <span>🛵 {inr(restaurant.delivery_fee)} delivery</span>
              {restaurant.rating_count > 0 && <span>★ {Number(restaurant.rating_avg).toFixed(1)} ({restaurant.rating_count})</span>}
              {restaurant.operating_hours?.length > 0 && <span>🕒 {restaurant.operating_hours.map((h) => `${DAYS[h.day_of_week]} ${h.open_time.slice(0, 5)}–${h.close_time.slice(0, 5)}`)[0]} …</span>}
            </div>
          </div>
        </div>

        {stockError && <Alert kind="warning">Live stock information is temporarily unavailable — you can still browse the menu.</Alert>}
        <label className="mb-4 inline-flex items-center gap-2 text-sm font-medium">
          <input type="checkbox" checked={vegOnly} onChange={(e) => setVegOnly(e.target.checked)} className="accent-emerald-600" /> Veg only
        </label>

        {grouped.length === 0 ? <Empty title="No dishes available right now" /> : grouped.map(([category, items]) => (
          <section key={category} className="mb-8">
            <h2 className="mb-3 text-lg font-bold">{category}</h2>
            <div className="card divide-y divide-ink-100">
              {items.map((item) => {
                const s = stock[item.id]
                const soldOut = s && s.quantity_available <= 0
                const qty = cart.quantityOf(item.id)
                return (
                  <div key={item.id} className="flex items-center gap-4 p-4">
                    <div className="flex-1">
                      <div className="flex items-center gap-2"><VegMark veg={item.is_veg} /><span className="font-semibold">{item.name}</span></div>
                      <div className="mt-0.5 text-sm font-semibold">{inr(item.price)}</div>
                      {item.description && <p className="mt-1 text-sm text-ink-500">{item.description}</p>}
                      {s?.low_stock && !soldOut && <p className="mt-1 text-xs font-semibold text-amber-700">Only {s.quantity_available} left</p>}
                    </div>
                    {canOrder && (soldOut ? (
                      <span className="chip bg-ink-100 text-ink-500">Sold out</span>
                    ) : qty > 0 && cart.restaurant?.id === restaurant.id ? (
                      <div className="flex items-center rounded-xl border border-brand-200">
                        <button className="px-3 py-1.5 font-bold text-brand-600" onClick={() => cart.setQuantity(item.id, qty - 1)}>−</button>
                        <span className="w-6 text-center text-sm font-bold">{qty}</span>
                        <button className="px-3 py-1.5 font-bold text-brand-600" disabled={s && qty >= s.quantity_available} onClick={() => cart.setQuantity(item.id, qty + 1)}>+</button>
                      </div>
                    ) : (
                      <button className="btn-secondary btn-sm border border-brand-200 text-brand-700" disabled={!restaurant.is_open} onClick={() => cart.add(restaurant, item)}>Add</button>
                    ))}
                  </div>
                )
              })}
            </div>
          </section>
        ))}
      </div>

      <aside className="lg:sticky lg:top-24 lg:self-start">
        <div className="card p-5">
          <h3 className="font-bold">Your cart</h3>
          {hereCount === 0 ? <p className="mt-2 text-sm text-ink-500">Add dishes to start an order.</p> : (
            <>
              <ul className="mt-3 space-y-2 text-sm">
                {cart.lines.map((l) => <li key={l.item.id} className="flex justify-between"><span>{l.quantity} × {l.item.name}</span><span>{inr(l.item.price * l.quantity)}</span></li>)}
              </ul>
              <div className="mt-3 flex justify-between border-t border-ink-100 pt-3 font-semibold"><span>Subtotal</span><span>{inr(cart.subtotal)}</span></div>
              <Link to="/cart" className="btn-primary mt-4 w-full">View cart · {hereCount} item{hereCount > 1 ? 's' : ''}</Link>
            </>
          )}
          {!user && <p className="mt-3 text-xs text-ink-500">You'll be asked to log in at checkout.</p>}
        </div>
      </aside>
    </div>
  )
}
