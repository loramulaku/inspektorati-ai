import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import { downloadFile } from '../../utils/download'
import { exportName, filterParams } from './helpers'

/* STEP 44: the register's data, shared by "Evidenca e lëndëve" (the summary) and "Regjistri i plotë i lëndëve" (the
   full table, its own page). The filters live in the address, so going from one page to the other (and back, or a
   reload) keeps them. */

export const NO_FILTERS = { nga: '', deri: '', lloji: '', statusi: '', brenda_afatit: '' }

// the filters of this tab, so that "←" (the browser's back) from the full register to /evidenca keeps them
const STORED = 'inspektorati.evidenca.filtrat'
function stored() {
  try {
    return sessionStorage.getItem(STORED) ?? ''
  } catch {
    return ''
  }
}
function store(query) {
  try {
    sessionStorage.setItem(STORED, query)
  } catch {
    // no storage (a private window): the address alone keeps them
  }
}

export default function useEvidenca() {
  const [params, setParams] = useSearchParams()
  const filters = Object.fromEntries(Object.keys(NO_FILTERS).map((key) => [key, params.get(key) ?? '']))
  const query = new URLSearchParams(filterParams(filters)).toString()
  const [data, setData] = useState(null)
  const [types, setTypes] = useState([])
  const [officers, setOfficers] = useState([])
  const [error, setError] = useState('')

  const latest = useRef(0)
  const load = useCallback(() => {
    // only the latest request's answer is shown: a slower answer for earlier filters is ignored
    const request = ++latest.current
    return api
      .get('/evidenca', { params: Object.fromEntries(new URLSearchParams(query)) })
      .then((response) => request === latest.current && setData(response.data))
      .catch((err) => request === latest.current && setError(errorMessage(err)))
  }, [query])

  useEffect(() => {
    load()
  }, [load])

  // opened without filters in the address (the back button, the menu): this tab's last filters
  useEffect(() => {
    const last = stored()
    if (!params.toString() && last) setParams(new URLSearchParams(last), { replace: true })
    // only when the page opens
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  useEffect(() => {
    store(query)
  }, [query])

  useEffect(() => {
    api.get('/llojet-parashtreses', { params: { te_gjitha: true } }).then(({ data: rows }) => setTypes(rows)).catch(() => setTypes([]))
    api.get('/evidenca/zyrtaret').then(({ data: rows }) => setOfficers(rows)).catch(() => setOfficers([]))
  }, [])

  const set = (field) => (event) => {
    const next = new URLSearchParams(params)
    if (event.target.value) next.set(field, event.target.value)
    else next.delete(field)
    setParams(next, { replace: true })
  }

  function download(extension) {
    setError('')
    downloadFile(`/evidenca/eksport.${extension}${query ? `?${query}` : ''}`, exportName('evidenca', filters, extension)).catch((err) =>
      setError(errorMessage(err)),
    )
  }

  return { filters, query, set, data, types, officers, error, setError, load, download }
}
