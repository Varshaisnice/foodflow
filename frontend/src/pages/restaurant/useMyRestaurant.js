import { useCallback, useEffect, useState } from 'react'
import { restaurantsApi } from '../../api/api'

/** Loads the restaurants owned by the logged-in restaurant admin. */
export function useMyRestaurant() {
  const [restaurants, setRestaurants] = useState(null)
  const [selectedId, setSelectedId] = useState(() => Number(localStorage.getItem('ff_restaurant')) || null)

  const reload = useCallback(() => restaurantsApi.mine().then(setRestaurants).catch(() => setRestaurants([])), [])
  useEffect(() => { reload() }, [reload])

  const restaurant = restaurants?.find((r) => r.id === selectedId) || restaurants?.[0] || null
  const select = (id) => { localStorage.setItem('ff_restaurant', id); setSelectedId(Number(id)) }
  return { restaurants, restaurant, select, reload, loading: restaurants === null }
}
