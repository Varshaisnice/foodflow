import { useEffect, useState } from 'react'
import { deliveriesApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { Alert, PageHeader, Spinner } from '../../components/ui'

export default function Profile() {
  const [form, setForm] = useState(null)
  const [msg, setMsg] = useState({ kind: 'success', text: '' })
  useEffect(() => { deliveriesApi.me().then((p) => setForm({ name: p.name, phone: p.phone || '', vehicle_type: p.vehicle_type, vehicle_number: p.vehicle_number || '' })) }, [])
  if (!form) return <Spinner />
  const save = async (e) => {
    e.preventDefault()
    try {
      await deliveriesApi.updateMe({ ...form, phone: form.phone || null, vehicle_number: form.vehicle_number || null })
      setMsg({ kind: 'success', text: 'Profile saved' })
    } catch (err) { setMsg({ kind: 'error', text: errorMessage(err) }) }
  }
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  return (
    <div className="mx-auto max-w-lg">
      <PageHeader title="Partner profile" subtitle="Stored in the Delivery Service" />
      <Alert kind={msg.kind} onClose={() => setMsg({ ...msg, text: '' })}>{msg.text}</Alert>
      <form onSubmit={save} className="card space-y-4 p-6">
        <div><label className="label">Name</label><input className="input" required value={form.name} onChange={set('name')} /></div>
        <div><label className="label">Phone</label><input className="input" value={form.phone} onChange={set('phone')} /></div>
        <div><label className="label">Vehicle</label>
          <select className="input" value={form.vehicle_type} onChange={set('vehicle_type')}>
            {['BIKE', 'SCOOTER', 'BICYCLE', 'CAR'].map((v) => <option key={v}>{v}</option>)}
          </select>
        </div>
        <div><label className="label">Vehicle number</label><input className="input" value={form.vehicle_number} onChange={set('vehicle_number')} /></div>
        <button className="btn-primary">Save</button>
      </form>
    </div>
  )
}
