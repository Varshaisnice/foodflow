import { useState } from 'react'
import { Link } from 'react-router-dom'
import { notificationsApi } from '../api/api'
import { Empty, PageHeader, Spinner, Toggle, timeAgo, usePolling } from '../components/ui'
import { useAuth } from '../context/AuthContext'

const ICONS = {
  OrderCreated: '🧾', PaymentSuccessful: '💳', PaymentFailed: '⚠️', OrderConfirmed: '✅', RestaurantAccepted: '👨‍🍳',
  RestaurantRejected: '❌', FoodPreparationStarted: '🔥', FoodReady: '🛍️', DeliveryAssigned: '🛵', OrderPickedUp: '📦',
  OrderOutForDelivery: '📍', OrderDelivered: '🎉', OrderCancelled: '🚫', RefundInitiated: '↩️',
}

export default function Notifications() {
  const { user } = useAuth()
  const [items, setItems] = useState(null)
  const [prefs, setPrefs] = useState(null)

  usePolling(() => notificationsApi.list().then(setItems).catch(() => setItems([])), 8000)
  usePolling(() => notificationsApi.preferences().then(setPrefs).catch(() => {}), 600000)

  const markAll = async () => {
    await notificationsApi.readAll()
    setItems((list) => list.map((n) => ({ ...n, is_read: true })))
  }
  const open = async (n) => {
    if (!n.is_read) {
      await notificationsApi.markRead(n.id)
      setItems((list) => list.map((x) => (x.id === n.id ? { ...x, is_read: true } : x)))
    }
  }
  const savePref = async (key, value) => setPrefs(await notificationsApi.setPreferences({ ...prefs, [key]: value }))
  const orderLink = (n) => (user.role === 'CUSTOMER' && n.order_id ? `/orders/${n.order_id}` : null)

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="Notifications" subtitle="Delivered asynchronously by the Notification Service from RabbitMQ events"
        actions={<button className="btn-secondary" onClick={markAll}>Mark all read</button>} />
      {prefs && (
        <div className="card mb-6 flex flex-wrap gap-6 p-4">
          <Toggle checked={prefs.in_app_enabled} onChange={(v) => savePref('in_app_enabled', v)} label="In-app notifications" />
          <Toggle checked={prefs.order_updates} onChange={(v) => savePref('order_updates', v)} label="Order updates" />
          <Toggle checked={prefs.email_enabled} onChange={(v) => savePref('email_enabled', v)} label="Email (simulated)" />
        </div>
      )}
      {items === null ? <Spinner /> : items.length === 0 ? (
        <Empty icon="🔔" title="No notifications yet">Updates about your orders will appear here.</Empty>
      ) : (
        <ul className="card divide-y divide-ink-100">
          {items.map((n) => {
            const link = orderLink(n)
            const body = (
              <div className="flex gap-4 px-5 py-4">
                <div className="text-2xl">{ICONS[n.event_type] || '🔔'}</div>
                <div className="flex-1">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold">{n.title}</span>
                    {!n.is_read && <span className="h-2 w-2 rounded-full bg-brand-500" />}
                  </div>
                  <p className="text-sm text-ink-700">{n.message}</p>
                  <p className="mt-1 text-xs text-ink-500">{timeAgo(n.created_at)} · {n.event_type}</p>
                </div>
              </div>
            )
            return (
              <li key={n.id} onClick={() => open(n)} className={`cursor-pointer transition hover:bg-ink-50 ${n.is_read ? 'opacity-70' : ''}`}>
                {link ? <Link to={link}>{body}</Link> : body}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
