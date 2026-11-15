const META = {
  CREATED: ['Created', 'bg-ink-100 text-ink-700'],
  PAYMENT_PENDING: ['Awaiting payment', 'bg-amber-100 text-amber-800'],
  PAYMENT_FAILED: ['Payment failed', 'bg-red-100 text-red-700'],
  CONFIRMED: ['Confirmed', 'bg-sky-100 text-sky-800'],
  ACCEPTED: ['Accepted', 'bg-indigo-100 text-indigo-800'],
  PREPARING: ['Preparing', 'bg-violet-100 text-violet-800'],
  READY_FOR_PICKUP: ['Ready for pickup', 'bg-fuchsia-100 text-fuchsia-800'],
  PICKED_UP: ['Picked up', 'bg-orange-100 text-orange-800'],
  OUT_FOR_DELIVERY: ['Out for delivery', 'bg-brand-100 text-brand-800'],
  DELIVERED: ['Delivered', 'bg-emerald-100 text-emerald-800'],
  CANCELLED: ['Cancelled', 'bg-ink-100 text-ink-500'],
  REJECTED: ['Rejected', 'bg-red-100 text-red-700'],
  // delivery statuses
  PENDING_ASSIGNMENT: ['Finding partner', 'bg-amber-100 text-amber-800'],
  ASSIGNED: ['Assigned', 'bg-sky-100 text-sky-800'],
  // payment statuses
  PAID: ['Paid', 'bg-emerald-100 text-emerald-800'],
  PENDING: ['Pending', 'bg-amber-100 text-amber-800'],
  COD_PENDING: ['Cash on delivery', 'bg-amber-100 text-amber-800'],
  FAILED: ['Failed', 'bg-red-100 text-red-700'],
  REFUNDED: ['Refunded', 'bg-violet-100 text-violet-800'],
  SUCCESS: ['Success', 'bg-emerald-100 text-emerald-800'],
  COMPLETED: ['Completed', 'bg-emerald-100 text-emerald-800'],
  VOID: ['Void', 'bg-ink-100 text-ink-500'],
}

export const statusLabel = (s) => META[s]?.[0] || s

export function StatusBadge({ status }) {
  const [label, cls] = META[status] || [status, 'bg-ink-100 text-ink-700']
  return <span className={`chip ${cls}`}>{label}</span>
}

const STEPS = [
  ['CONFIRMED', 'Confirmed', '✅'],
  ['ACCEPTED', 'Accepted', '👨‍🍳'],
  ['PREPARING', 'Preparing', '🔥'],
  ['READY_FOR_PICKUP', 'Ready', '🛍️'],
  ['PICKED_UP', 'Picked up', '🛵'],
  ['OUT_FOR_DELIVERY', 'On the way', '📍'],
  ['DELIVERED', 'Delivered', '🎉'],
]
const ORDER = ['CREATED', 'PAYMENT_PENDING', ...STEPS.map((s) => s[0])]

export function OrderTimeline({ status }) {
  if (['CANCELLED', 'REJECTED', 'PAYMENT_FAILED'].includes(status)) {
    return <div className="rounded-xl bg-red-50 px-4 py-3 text-sm font-medium text-red-800">This order is {statusLabel(status).toLowerCase()}.</div>
  }
  const current = ORDER.indexOf(status)
  return (
    <ol className="grid grid-cols-7 gap-1">
      {STEPS.map(([key, label, icon]) => {
        const idx = ORDER.indexOf(key)
        const done = current >= idx
        const active = current === idx
        return (
          <li key={key} className="flex flex-col items-center text-center">
            <div className={`flex h-10 w-10 items-center justify-center rounded-full text-lg transition ${done ? 'bg-brand-500 shadow-lg shadow-brand-200' : 'bg-ink-100 grayscale'} ${active ? 'ring-4 ring-brand-100 animate-pulse' : ''}`}>
              {icon}
            </div>
            <span className={`mt-2 text-[11px] font-semibold leading-tight ${done ? 'text-ink-900' : 'text-ink-500'}`}>{label}</span>
          </li>
        )
      })}
    </ol>
  )
}
