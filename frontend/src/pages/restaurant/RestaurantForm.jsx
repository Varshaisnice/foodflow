import { useState } from 'react'

const EMPTY = { name: '', cuisine: '', description: '', address: '', city: '', phone: '', image_url: '', delivery_fee: 30, avg_prep_minutes: 25 }

export default function RestaurantForm({ initial, onSubmit, submitLabel = 'Save' }) {
  const [f, setF] = useState(() => ({ ...EMPTY, ...(initial || {}) }))
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const submit = (e) => {
    e.preventDefault()
    onSubmit({
      name: f.name, cuisine: f.cuisine, description: f.description || '', address: f.address, city: f.city || '',
      phone: f.phone || null, image_url: f.image_url || null,
      delivery_fee: Number(f.delivery_fee), avg_prep_minutes: Number(f.avg_prep_minutes),
    })
  }
  return (
    <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2">
      <div><label className="label">Restaurant name</label><input className="input" required value={f.name} onChange={set('name')} /></div>
      <div><label className="label">Cuisine</label><input className="input" required placeholder="North Indian" value={f.cuisine} onChange={set('cuisine')} /></div>
      <div className="sm:col-span-2"><label className="label">Description</label><textarea className="input" rows={2} value={f.description} onChange={set('description')} /></div>
      <div><label className="label">Address</label><input className="input" required value={f.address} onChange={set('address')} /></div>
      <div><label className="label">City</label><input className="input" value={f.city} onChange={set('city')} /></div>
      <div><label className="label">Phone</label><input className="input" value={f.phone || ''} onChange={set('phone')} /></div>
      <div><label className="label">Image URL</label><input className="input" value={f.image_url || ''} onChange={set('image_url')} /></div>
      <div><label className="label">Delivery fee (₹)</label><input className="input" type="number" min="0" step="0.01" value={f.delivery_fee} onChange={set('delivery_fee')} /></div>
      <div><label className="label">Avg. preparation (min)</label><input className="input" type="number" min="1" value={f.avg_prep_minutes} onChange={set('avg_prep_minutes')} /></div>
      <div className="sm:col-span-2"><button className="btn-primary">{submitLabel}</button></div>
    </form>
  )
}
