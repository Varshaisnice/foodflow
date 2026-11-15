import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { inventoryApi, restaurantsApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { Alert, Empty, Modal, PageHeader, Spinner, Toggle, VegMark, inr } from '../../components/ui'
import { useMyRestaurant } from './useMyRestaurant'

const BLANK = { name: '', description: '', price: '', category_id: '', is_veg: true, is_available: true, image_url: '', initial_stock: 50 }

export default function MenuManagement() {
  const { restaurant, loading } = useMyRestaurant()
  const [items, setItems] = useState(null)
  const [categories, setCategories] = useState([])
  const [stock, setStock] = useState({})
  const [editing, setEditing] = useState(null)
  const [newCategory, setNewCategory] = useState('')
  const [error, setError] = useState('')
  const [stockDraft, setStockDraft] = useState({})

  const load = useCallback(async () => {
    if (!restaurant) return
    const [m, c] = await Promise.all([restaurantsApi.menu(restaurant.id, true), restaurantsApi.categories(restaurant.id)])
    setItems(m)
    setCategories(c)
    inventoryApi.manage(restaurant.id)
      .then((rows) => setStock(Object.fromEntries(rows.map((r) => [r.menu_item_id, r]))))
      .catch(() => setError('Inventory Service unavailable — stock levels are hidden, menu editing still works.'))
  }, [restaurant])
  useEffect(() => { load().catch((e) => setError(errorMessage(e))) }, [load])

  if (loading) return <Spinner />
  if (!restaurant) return <Empty title="Create your restaurant first"><Link className="btn-primary mt-4" to="/restaurant">Set up restaurant</Link></Empty>

  const run = async (fn) => {
    setError('')
    try { await fn(); await load() } catch (e) { setError(errorMessage(e)) }
  }

  const saveItem = () => run(async () => {
    const body = {
      name: editing.name, description: editing.description || '', price: Number(editing.price),
      category_id: editing.category_id ? Number(editing.category_id) : null, is_veg: editing.is_veg,
      is_available: editing.is_available, image_url: editing.image_url || null,
    }
    if (editing.id) await restaurantsApi.updateItem(restaurant.id, editing.id, body)
    else {
      await restaurantsApi.addItem(restaurant.id, { ...body, initial_stock: Number(editing.initial_stock) })
      // inventory is created asynchronously from the MenuItemCreated event
      setTimeout(() => load(), 1200)
    }
    setEditing(null)
  })

  const saveStock = (itemId) => run(async () => {
    await inventoryApi.setStock(itemId, Number(stockDraft[itemId]), stock[itemId]?.low_stock_threshold ?? 5)
    setStockDraft((d) => { const n = { ...d }; delete n[itemId]; return n })
  })

  return (
    <div>
      <PageHeader title="Menu & stock" subtitle={`${restaurant.name} · menu from Restaurant Service, stock from Inventory Service`}
        actions={<button className="btn-primary" onClick={() => setEditing({ ...BLANK })}>+ Add dish</button>} />
      <Alert onClose={() => setError('')}>{error}</Alert>

      <div className="card mb-6 flex flex-wrap items-center gap-2 p-4">
        <span className="mr-2 text-sm font-semibold">Categories:</span>
        {categories.map((c) => (
          <span key={c.id} className="chip gap-1 bg-ink-100 text-ink-700">
            {c.name}
            <button className="text-ink-500 hover:text-red-600" title="Delete category" onClick={() => window.confirm(`Delete category ${c.name}?`) && run(() => restaurantsApi.deleteCategory(restaurant.id, c.id))}>×</button>
          </span>
        ))}
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (newCategory.trim()) run(async () => { await restaurantsApi.addCategory(restaurant.id, { name: newCategory.trim() }); setNewCategory('') }) }}>
          <input className="input w-40 py-1.5" placeholder="New category" value={newCategory} onChange={(e) => setNewCategory(e.target.value)} />
          <button className="btn-secondary btn-sm">Add</button>
        </form>
      </div>

      {items === null ? <Spinner /> : items.length === 0 ? <Empty icon="📋" title="No dishes yet">Add your first dish to start selling.</Empty> : (
        <div className="card overflow-x-auto">
          <table className="w-full">
            <thead className="border-b border-ink-100"><tr>
              <th className="table-head">Dish</th><th className="table-head">Category</th><th className="table-head">Price</th>
              <th className="table-head">Available</th><th className="table-head">Stock</th><th className="table-head" />
            </tr></thead>
            <tbody className="divide-y divide-ink-100">
              {items.map((item) => {
                const s = stock[item.id]
                const draft = stockDraft[item.id]
                return (
                  <tr key={item.id}>
                    <td className="table-cell"><div className="flex items-center gap-2"><VegMark veg={item.is_veg} /><span className="font-semibold">{item.name}</span></div><div className="text-xs text-ink-500">{item.description}</div></td>
                    <td className="table-cell text-ink-500">{item.category_name || '—'}</td>
                    <td className="table-cell font-semibold">{inr(item.price)}</td>
                    <td className="table-cell"><Toggle checked={item.is_available} onChange={(v) => run(() => restaurantsApi.setItemAvailability(restaurant.id, item.id, v))} /></td>
                    <td className="table-cell">
                      {s ? (
                        <div className="flex items-center gap-2">
                          <input type="number" min="0" className={`input w-20 py-1.5 ${s.quantity_available <= s.low_stock_threshold ? 'border-amber-400' : ''}`}
                            value={draft ?? s.quantity_available} onChange={(e) => setStockDraft({ ...stockDraft, [item.id]: e.target.value })} />
                          {draft !== undefined && <button className="btn-primary btn-sm" onClick={() => saveStock(item.id)}>Save</button>}
                          {s.quantity_reserved > 0 && <span className="text-xs text-ink-500">{s.quantity_reserved} held</span>}
                        </div>
                      ) : <span className="text-xs text-ink-500">syncing…</span>}
                    </td>
                    <td className="table-cell text-right">
                      <button className="btn-ghost btn-sm" onClick={() => setEditing({ ...item, category_id: item.category_id || '', image_url: item.image_url || '' })}>Edit</button>
                      <button className="btn-ghost btn-sm text-red-600" onClick={() => window.confirm(`Delete ${item.name}?`) && run(() => restaurantsApi.deleteItem(restaurant.id, item.id))}>Delete</button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      <Modal open={!!editing} title={editing?.id ? 'Edit dish' : 'Add dish'} onClose={() => setEditing(null)}
        footer={<><button className="btn-ghost" onClick={() => setEditing(null)}>Cancel</button><button className="btn-primary" disabled={!editing?.name || !(Number(editing?.price) > 0)} onClick={saveItem}>Save</button></>}>
        {editing && (
          <div className="grid grid-cols-2 gap-3">
            <div className="col-span-2"><label className="label">Name</label><input className="input" value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} /></div>
            <div className="col-span-2"><label className="label">Description</label><textarea className="input" rows={2} value={editing.description} onChange={(e) => setEditing({ ...editing, description: e.target.value })} /></div>
            <div><label className="label">Price (₹)</label><input className="input" type="number" min="1" step="0.01" value={editing.price} onChange={(e) => setEditing({ ...editing, price: e.target.value })} /></div>
            <div><label className="label">Category</label>
              <select className="input" value={editing.category_id} onChange={(e) => setEditing({ ...editing, category_id: e.target.value })}>
                <option value="">Uncategorised</option>
                {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </div>
            {!editing.id && <div><label className="label">Initial stock</label><input className="input" type="number" min="0" value={editing.initial_stock} onChange={(e) => setEditing({ ...editing, initial_stock: e.target.value })} /></div>}
            <div className={editing.id ? 'col-span-2' : ''}><label className="label">Image URL</label><input className="input" value={editing.image_url} onChange={(e) => setEditing({ ...editing, image_url: e.target.value })} /></div>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-emerald-600" checked={editing.is_veg} onChange={(e) => setEditing({ ...editing, is_veg: e.target.checked })} /> Vegetarian</label>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-500" checked={editing.is_available} onChange={(e) => setEditing({ ...editing, is_available: e.target.checked })} /> Available</label>
          </div>
        )}
      </Modal>
    </div>
  )
}
