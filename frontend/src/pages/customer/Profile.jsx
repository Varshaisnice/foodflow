import { useEffect, useState } from 'react'
import { usersApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { Alert, Modal, PageHeader, Spinner } from '../../components/ui'
import { useAuth } from '../../context/AuthContext'

const BLANK = { label: 'Home', line1: '', line2: '', city: '', state: '', postal_code: '', landmark: '', is_default: false }

export default function Profile() {
  const { updateUser } = useAuth()
  const [profile, setProfile] = useState(null)
  const [form, setForm] = useState({})
  const [addresses, setAddresses] = useState([])
  const [editing, setEditing] = useState(null)
  const [msg, setMsg] = useState({ kind: 'success', text: '' })

  const load = () => {
    usersApi.profile().then((p) => { setProfile(p); setForm({ full_name: p.user.full_name, phone: p.user.phone || '', bio: p.bio || '' }) })
    usersApi.addresses().then(setAddresses)
  }
  useEffect(load, [])

  const saveProfile = async (e) => {
    e.preventDefault()
    try {
      const p = await usersApi.updateProfile({ ...form, phone: form.phone || null })
      setProfile(p)
      updateUser(p.user)
      setMsg({ kind: 'success', text: 'Profile saved' })
    } catch (err) { setMsg({ kind: 'error', text: errorMessage(err) }) }
  }

  const saveAddress = async () => {
    try {
      const body = { ...editing, line2: editing.line2 || null, landmark: editing.landmark || null }
      if (editing.id) await usersApi.updateAddress(editing.id, body)
      else await usersApi.addAddress(body)
      setEditing(null)
      setAddresses(await usersApi.addresses())
    } catch (err) { setMsg({ kind: 'error', text: errorMessage(err) }) }
  }

  const remove = async (id) => {
    if (!window.confirm('Delete this address?')) return
    await usersApi.deleteAddress(id)
    setAddresses(await usersApi.addresses())
  }

  if (!profile) return <Spinner />
  const field = (k, label, props = {}) => (
    <div><label className="label">{label}</label><input className="input" value={editing[k] || ''} onChange={(e) => setEditing({ ...editing, [k]: e.target.value })} {...props} /></div>
  )

  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader title="Profile & addresses" subtitle={profile.user.email} />
      <Alert kind={msg.kind} onClose={() => setMsg({ ...msg, text: '' })}>{msg.text}</Alert>
      <div className="grid gap-6 md:grid-cols-2">
        <form onSubmit={saveProfile} className="card space-y-4 p-6">
          <h2 className="font-bold">Personal details</h2>
          <div><label className="label">Full name</label><input className="input" required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></div>
          <div><label className="label">Phone</label><input className="input" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></div>
          <div><label className="label">About you</label><textarea className="input" rows={3} value={form.bio} onChange={(e) => setForm({ ...form, bio: e.target.value })} /></div>
          <button className="btn-primary">Save profile</button>
        </form>
        <div className="card p-6">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-bold">Saved addresses</h2>
            <button className="btn-secondary btn-sm" onClick={() => setEditing({ ...BLANK })}>+ Add</button>
          </div>
          {addresses.length === 0 && <p className="text-sm text-ink-500">No addresses saved yet.</p>}
          <ul className="space-y-3">
            {addresses.map((a) => (
              <li key={a.id} className="rounded-xl border border-ink-100 p-3 text-sm">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{a.label} {a.is_default && <span className="chip ml-1 bg-brand-50 text-brand-700">Default</span>}</span>
                  <span className="flex gap-1">
                    <button className="btn-ghost btn-sm" onClick={() => setEditing({ ...a })}>Edit</button>
                    <button className="btn-ghost btn-sm text-red-600" onClick={() => remove(a.id)}>Delete</button>
                  </span>
                </div>
                <p className="text-ink-700">{[a.line1, a.line2, a.city, a.state, a.postal_code].filter(Boolean).join(', ')}</p>
              </li>
            ))}
          </ul>
        </div>
      </div>
      <Modal open={!!editing} title={editing?.id ? 'Edit address' : 'New address'} onClose={() => setEditing(null)}
        footer={<><button className="btn-ghost" onClick={() => setEditing(null)}>Cancel</button><button className="btn-primary" onClick={saveAddress}>Save</button></>}>
        {editing && (
          <div className="grid grid-cols-2 gap-3">
            <div className="col-span-2">{field('label', 'Label')}</div>
            <div className="col-span-2">{field('line1', 'Address line 1', { required: true })}</div>
            <div className="col-span-2">{field('line2', 'Address line 2')}</div>
            {field('city', 'City')}{field('state', 'State')}
            {field('postal_code', 'PIN code')}{field('landmark', 'Landmark')}
            <label className="col-span-2 flex items-center gap-2 text-sm"><input type="checkbox" className="accent-brand-500" checked={editing.is_default} onChange={(e) => setEditing({ ...editing, is_default: e.target.checked })} /> Use as default</label>
          </div>
        )}
      </Modal>
    </div>
  )
}
