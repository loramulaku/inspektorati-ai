import { useCallback, useEffect, useState } from 'react'
import { api } from '../../api/client'
import { DATA_TIMEOUT, requestProblem } from './problem'

/* The municipality boundary, the villages and the streets (GET /harta/vendet, public, taken
   once from OpenStreetMap and stored in the app). Loaded once per page load and shared by the
   map page, the citizen picker and the case mini-map. A failed load is not kept: retry() (and
   the next page that needs the places) asks again. */

let cached = null
let pending = null

export function loadPlaces() {
  if (cached) return Promise.resolve(cached)
  pending ??= api.get('/harta/vendet', { timeout: DATA_TIMEOUT }).then(({ data }) => {
    cached = data
    return data
  }).finally(() => {
    pending = null
  })
  return pending
}

/** { places, problem (see problem.js) | null, retry() } */
export function usePlaces() {
  const [places, setPlaces] = useState(cached)
  const [problem, setProblem] = useState(null)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    // already loaded (here or by another map): resolves at once with the same object
    let alive = true
    loadPlaces().then((data) => alive && setPlaces(data)).catch((error) => alive && setProblem(requestProblem(error)))
    return () => {
      alive = false
    }
  }, [attempt])
  const retry = useCallback(() => {
    setProblem(null)
    setAttempt((value) => value + 1)
  }, [])
  return { places, problem, retry }
}
