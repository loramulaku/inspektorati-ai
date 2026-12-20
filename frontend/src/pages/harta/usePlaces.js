import { useEffect, useState } from 'react'
import { api } from '../../api/client'

/* The municipality boundary, the villages and the streets (GET /harta/vendet, public, taken
   once from OpenStreetMap and stored in the app). Loaded once per page load and shared by the
   map page, the citizen picker and the case mini-map. */

let cached = null
let pending = null

export function loadPlaces() {
  if (cached) return Promise.resolve(cached)
  pending ??= api.get('/harta/vendet').then(({ data }) => {
    cached = data
    return data
  }).finally(() => {
    pending = null
  })
  return pending
}

export function usePlaces() {
  const [places, setPlaces] = useState(cached)
  const [error, setError] = useState(false)
  useEffect(() => {
    if (cached) return undefined
    let alive = true
    loadPlaces().then((data) => alive && setPlaces(data)).catch(() => alive && setError(true))
    return () => {
      alive = false
    }
  }, [])
  return { places, error }
}
