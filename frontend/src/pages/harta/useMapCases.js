import { useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'

/* The cases on the map (STEP 32): GET /harta/rastet with the filters, done by the server (role
   scoping included). A filter change waits 250 ms (typing dates, ticking several boxes), and an
   older answer that arrives late never replaces a newer one. */

const DEBOUNCE = 250

/** The filters as the API's query string (repeated keys for the lists). */
export function mapQuery(filters) {
  const query = new URLSearchParams()
  for (const key of filters.nenkategorite) query.append('nenkategoria', key)
  for (const group of filters.statuset) query.append('statusi', group)
  if (filters.periudha) query.set('periudha', filters.periudha)
  if (filters.periudha === 'custom') {
    if (filters.nga) query.set('nga', filters.nga)
    if (filters.deri) query.set('deri', filters.deri)
  }
  if (filters.inspektori) query.set('inspektori_id', filters.inspektori)
  if (filters.fshati) query.set('vendbanimi', filters.fshati)
  return query.toString()
}

export function useMapCases(filters) {
  const [state, setState] = useState({ cases: null, inspectors: [], unlocated: 0, error: false })
  const [version, setVersion] = useState(0)
  const latest = useRef(0)
  const loaded = useRef(false) // the first load is not delayed
  const query = mapQuery(filters)

  useEffect(() => {
    const call = ++latest.current
    const timer = setTimeout(async () => {
      try {
        const { data } = await api.get(`/harta/rastet${query ? `?${query}` : ''}`)
        if (call !== latest.current) return
        loaded.current = true
        setState({ cases: data.rastet, inspectors: data.inspektoret ?? [], unlocated: data.pa_vendndodhje ?? 0, error: false })
      } catch {
        if (call === latest.current) setState((current) => ({ ...current, error: true }))
      }
    }, loaded.current ? DEBOUNCE : 0)
    return () => clearTimeout(timer)
  }, [query, version])

  return { ...state, reload: () => setVersion((v) => v + 1) }
}
