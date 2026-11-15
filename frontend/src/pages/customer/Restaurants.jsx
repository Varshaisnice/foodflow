import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { restaurantsApi } from '../../api/api'
import { errorMessage } from '../../api/client'
import { Alert, Empty, PageHeader, Spinner, inr } from '../../components/ui'

const FALLBACK = 'https://images.unsplash.com/photo-1504674900247-0877df9cc836?w=800'

export default function Restaurants() {
  const [list, setList] = useState(null)
  const [cuisines, setCuisines] = useState([])
  const [search, setSearch] = useState('')
  const [cuisine, setCuisine] = useState('')
  const [error, setError] = useState('')

  useEffect(() => { restaurantsApi.cuisines().then(setCuisines).catch(() => {}) }, [])
  useEffect(() => {
    const t = setTimeout(() => {
      restaurantsApi.list({ search: search || undefined, cuisine: cuisine || undefined })
        .then((r) => { setList(r); setError('') })
        .catch((e) => { setError(errorMessage(e)); setList([]) })
    }, 250)
    return () => clearTimeout(t)
  }, [search, cuisine])

  return (
    <div>
      <PageHeader title="Restaurants near you" subtitle="Served by the Restaurant Service" />
      <div className="mb-6 flex flex-col gap-3 sm:flex-row">
        <input className="input sm:max-w-sm" placeholder="Search by name or cuisine…" value={search} onChange={(e) => setSearch(e.target.value)} />
        <div className="flex flex-wrap gap-2">
          {['', ...cuisines].map((c) => (
            <button key={c || 'all'} onClick={() => setCuisine(c)}
              className={`chip px-3 py-1.5 text-sm ${cuisine === c ? 'bg-ink-900 text-white' : 'bg-white text-ink-700 ring-1 ring-ink-100 hover:bg-ink-100'}`}>
              {c || 'All'}
            </button>
          ))}
        </div>
      </div>
      <Alert>{error}</Alert>
      {list === null ? <Spinner /> : list.length === 0 ? (
        <Empty icon="🔍" title="No restaurants found">Try a different search or cuisine.</Empty>
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {list.map((r) => (
            <Link key={r.id} to={`/restaurants/${r.id}`} className="card group overflow-hidden transition hover:-translate-y-0.5 hover:shadow-lg">
              <div className="relative h-44 overflow-hidden bg-ink-100">
                <img src={r.image_url || FALLBACK} alt="" className={`h-full w-full object-cover transition duration-500 group-hover:scale-105 ${r.is_open ? '' : 'grayscale'}`} onError={(e) => { e.currentTarget.src = FALLBACK }} />
                {!r.is_open && <span className="chip absolute left-3 top-3 bg-ink-900 text-white">Closed now</span>}
              </div>
              <div className="p-4">
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-bold">{r.name}</h3>
                  {r.rating_count > 0 && <span className="chip bg-emerald-600 text-white">★ {Number(r.rating_avg).toFixed(1)}</span>}
                </div>
                <p className="text-sm text-ink-500">{r.cuisine} · {r.city}</p>
                <p className="mt-2 text-xs text-ink-500">~{r.avg_prep_minutes} min · Delivery {inr(r.delivery_fee)}</p>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
