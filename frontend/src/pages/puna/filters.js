import { fold, matchesAll } from '../../utils/search'

/* The filters of the work lists (STEP 40): "Kërkesat e mia", "Procesverbalet", "Vendimet" and the director's
   finished procesverbale and decisions. Pure, so Vitest covers them. The values live in the URL
   (?q=&inspektori=&nenkategoria=&statusi=&nga=&deri=), so a reload or a shared link keeps them. */

export const FILTER_KEYS = ['q', 'inspektori', 'nenkategoria', 'statusi', 'nga', 'deri']

/** The filters in the URL (missing = ''). */
export function readFilters(params) {
  return Object.fromEntries(FILTER_KEYS.map((key) => [key, params.get(key) ?? '']))
}

/** The URL params with one filter set (or removed when blank), keeping the others (the tab too). */
export function withFilter(params, key, value) {
  const next = new URLSearchParams(params)
  if (value === '' || value === null || value === undefined) next.delete(key)
  else next.set(key, String(value))
  return next
}

/** The URL params without any filter (the tab stays). */
export function withoutFilters(params) {
  const next = new URLSearchParams(params)
  FILTER_KEYS.forEach((key) => next.delete(key))
  return next
}

/** Is any filter set? */
export function hasFilters(filters) {
  return FILTER_KEYS.some((key) => filters[key])
}

/** A date or a date-time ("2026-12-28" / "2026-12-28T09:30:00") as its day ("2026-12-28"), else ''. */
export function dayOf(value) {
  const match = /^\d{4}-\d{2}-\d{2}/.exec(String(value ?? ''))
  return match ? match[0] : ''
}

/**
 * The rows that pass every filter set. `fields(row)` says what each filter looks at:
 * { texts: [..] (the search), inspectors: [names], subcategory, status, day } — a filter left blank
 * lets every row through; a row without a day is left out once a date range is set.
 */
export function applyFilters(rows, filters, fields) {
  return (rows ?? []).filter((row) => {
    const f = fields(row)
    if (filters.q && !matchesAll(filters.q, f.texts ?? [])) return false
    if (filters.inspektori && !(f.inspectors ?? []).some((name) => fold(name) === fold(filters.inspektori))) return false
    if (filters.nenkategoria && f.subcategory !== filters.nenkategoria) return false
    if (filters.statusi && !(Array.isArray(f.status) ? f.status : [f.status]).includes(filters.statusi)) return false
    const day = dayOf(f.day)
    if ((filters.nga || filters.deri) && !day) return false
    if (filters.nga && day < filters.nga) return false
    if (filters.deri && day > filters.deri) return false
    return true
  })
}

/** The distinct, non-empty values for a dropdown, sorted the Albanian way. */
export function choices(values) {
  return [...new Set(values.flat().filter(Boolean))].sort((a, b) => a.localeCompare(b, 'sq'))
}
