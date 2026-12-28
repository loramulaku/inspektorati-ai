import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../../api/client'
import { DATA_TIMEOUT, requestProblem } from './problem'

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
  if (filters.q?.trim()) query.set('q', filters.q.trim()) // STEP 39: the search, done by the server
  return query.toString()
}

/** { cases (null until the first answer), inspectors, unlocated, problem (see problem.js) | null,
    reload() } — reload() also clears a problem (it is the "Provo përsëri" of the cases). */
export function useMapCases(filters) {
  const [state, setState] = useState({ cases: null, inspectors: [], unlocated: 0, problem: null, loadedFor: null })
  const [version, setVersion] = useState(0)
  const latest = useRef(0)
  const loaded = useRef(false) // the first load is not delayed
  const query = mapQuery(filters)

  useEffect(() => {
    const call = ++latest.current
    const timer = setTimeout(async () => {
      try {
        const { data } = await api.get(`/harta/rastet${query ? `?${query}` : ''}`, { timeout: DATA_TIMEOUT })
        if (call !== latest.current) return
        loaded.current = true
        // loadedFor: the query these cases answer (a search shows its results only once they are its own)
        setState({ cases: data.rastet, inspectors: data.inspektoret ?? [], unlocated: data.pa_vendndodhje ?? 0, problem: null, loadedFor: query })
      } catch (error) {
        if (call === latest.current) setState((current) => ({ ...current, problem: requestProblem(error) }))
      }
    }, loaded.current ? DEBOUNCE : 0)
    return () => clearTimeout(timer)
  }, [query, version])

  const reload = useCallback(() => {
    setState((current) => ({ ...current, problem: null }))
    setVersion((v) => v + 1)
  }, [])
  return { ...state, reload }
}
