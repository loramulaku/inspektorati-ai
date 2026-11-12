/* Pure helpers for the admin pages (tested with Vitest). */

/** The query string of GET /admin/audit: only the filters that are set. */
export function auditParams(filters, page, perPage = 25) {
  const params = { page, per_page: perPage }
  for (const [key, value] of Object.entries(filters)) {
    if (value !== '' && value !== null && value !== undefined) params[key] = value
  }
  return params
}

/** Number of pages (at least 1). */
export function pageCount(total, perPage) {
  return Math.max(1, Math.ceil(total / perPage))
}

/** A recorded value as short text: {"a": 1, "b": "x"} → "a: 1 · b: x"; nothing → "—". */
export function auditValues(value) {
  if (value === null || value === undefined) return '—'
  if (typeof value !== 'object') return String(value)
  const parts = Object.entries(value).map(([key, v]) => `${key}: ${v !== null && typeof v === 'object' ? JSON.stringify(v) : v}`)
  return parts.length ? parts.join(' · ') : '—'
}
