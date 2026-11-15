import { useEffect, useState } from 'react'
import { deliveriesApi } from '../../api/api'
import { Empty, PageHeader, Spinner, Stat, fmtDate, inr } from '../../components/ui'

export default function Completed() {
  const [rows, setRows] = useState(null)
  useEffect(() => { deliveriesApi.history().then(setRows).catch(() => setRows([])) }, [])
  if (rows === null) return <Spinner />
  const cash = rows.filter((d) => d.payment_method === 'COD').reduce((s, d) => s + d.order_total, 0)
  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader title="Completed deliveries" />
      <div className="mb-6 grid gap-4 sm:grid-cols-2">
        <Stat label="Deliveries" value={rows.length} />
        <Stat label="Cash collected (COD)" value={inr(cash)} />
      </div>
      {rows.length === 0 ? <Empty icon="📦" title="No completed deliveries yet" /> : (
        <div className="card divide-y divide-ink-100">
          {rows.map((d) => (
            <div key={d.id} className="flex flex-wrap items-center justify-between gap-2 p-4 text-sm">
              <div><div className="font-semibold">Order #{d.order_id} · {d.restaurant_name}</div><div className="text-ink-500">{d.delivery_address}</div></div>
              <div className="text-right"><div>{inr(d.order_total)} · {d.payment_method}</div><div className="text-xs text-ink-500">{fmtDate(d.delivered_at)}</div></div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
