import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ordersApi, restaurantsApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { Alert, Modal, PageHeader, Spinner, Stat, Toggle, inr, usePolling } from '../../components/ui'
import RestaurantForm from './RestaurantForm'
import { useMyRestaurant } from './useMyRestaurant'

export default function Overview() {
  const { restaurants, restaurant, select, reload, loading } = useMyRestaurant()
  const [stats, setStats] = useState(null)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState(false)

  usePolling(() => ordersApi.restaurantStats().then(setStats).catch(() => {}), 10000)

  if (loading) return <Spinner />

  const create = async (body) => {
    try { const r = await restaurantsApi.create(body); select(r.id); await reload() } catch (e) { setError(errorMessage(e)) }
  }
  const update = async (body) => {
    try { await restaurantsApi.update(restaurant.id, body); setEditing(false); await reload() } catch (e) { setError(errorMessage(e)) }
  }
  const toggleOpen = async (open) => {
    try { await restaurantsApi.setOpen(restaurant.id, open); await reload() } catch (e) { setError(errorMessage(e)) }
  }

  if (!restaurant) {
    return (
      <div className="mx-auto max-w-2xl">
        <PageHeader title="Set up your restaurant" subtitle="Create your restaurant profile to start receiving orders" />
        <Alert>{error}</Alert>
        <div className="card p-6"><RestaurantForm onSubmit={create} submitLabel="Create restaurant" /></div>
      </div>
    )
  }

  return (
    <div>
      <PageHeader
        title={restaurant.name}
        subtitle={`${restaurant.cuisine} · ${restaurant.address}${restaurant.is_active ? '' : ' · ⚠ deactivated by admin'}`}
        actions={<>
          {restaurants.length > 1 && (
            <select className="input w-auto" value={restaurant.id} onChange={(e) => select(e.target.value)}>
              {restaurants.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select>
          )}
          <button className="btn-secondary" onClick={() => setEditing(true)}>Edit details</button>
        </>}
      />
      <Alert>{error}</Alert>
      <div className="card mb-6 flex flex-wrap items-center justify-between gap-4 p-5">
        <div>
          <div className="font-semibold">{restaurant.is_open ? 'You are open for orders' : 'You are closed'}</div>
          <div className="text-sm text-ink-500">Customers can only order while you are open.</div>
        </div>
        <Toggle checked={restaurant.is_open} onChange={toggleOpen} label={restaurant.is_open ? 'Open' : 'Closed'} />
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Awaiting acceptance" value={stats?.awaiting_acceptance ?? '—'} accent="text-brand-600" />
        <Stat label="Active orders" value={stats?.active_orders ?? '—'} />
        <Stat label="Orders today" value={stats?.orders_today ?? '—'} />
        <Stat label="Delivered revenue" value={stats ? inr(stats.revenue_delivered) : '—'} hint={`${stats?.delivered_total ?? 0} delivered orders`} />
      </div>
      <div className="mt-6 grid gap-4 sm:grid-cols-3">
        <Link to="/restaurant/orders" className="card p-5 transition hover:shadow-lg"><div className="text-2xl">📥</div><div className="mt-2 font-bold">Incoming orders</div><div className="text-sm text-ink-500">Accept, reject and update preparation</div></Link>
        <Link to="/restaurant/menu" className="card p-5 transition hover:shadow-lg"><div className="text-2xl">📋</div><div className="mt-2 font-bold">Menu & stock</div><div className="text-sm text-ink-500">Dishes, prices, availability, inventory</div></Link>
        <Link to="/restaurant/history" className="card p-5 transition hover:shadow-lg"><div className="text-2xl">🗂️</div><div className="mt-2 font-bold">Order history</div><div className="text-sm text-ink-500">Completed and cancelled orders</div></Link>
      </div>
      <Modal open={editing} title="Restaurant details" onClose={() => setEditing(false)}>
        <RestaurantForm initial={restaurant} onSubmit={update} />
      </Modal>
    </div>
  )
}
