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

/* STEP 27: the audit details in words. A field's code value (status, urgency, result, role,
   procesverbal status) is shown with its label, never the raw code; field names get labels
   (auditFields.<name>), unknown ones are spelled out ("data_fillimit" → "Data fillimit"). */
const VALUE_KEYS = {
  status: 'status', kerkesa_status: 'status', statusi: 'status',
  urgjenca: 'urgency', urgjenca_ai: 'urgency', urgjenca_propozuar: 'urgency',
  rezultati: 'results', role: 'roles', roli: 'roles',
  burimi_i_pyetjes: 'legal.querySource', lloji: 'leaveTypes', // a leave's type; a submission type is a name
}
// The procesverbal's own two statuses (draft / perfunduar) are not request statuses.
const PV_STATUSES = ['draft', 'perfunduar']
// STEP 36: a report's kind and status, and a fine decision's status, have their own labels (a report's
// "vjetor" is the annual report, not an annual leave).
const ENTITY_VALUE_KEYS = {
  raport: { lloji: 'reports.kind', status: 'reports.status' },
  vendim_gjobe: { statusi: 'fineDecision.status' },
}

function fieldLabel(t, key) {
  const spelled = key.replace(/_/g, ' ')
  return t(`auditFields.${key}`, { defaultValue: spelled.charAt(0).toUpperCase() + spelled.slice(1) })
}

function valueText(t, key, value, entity) {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'boolean') return t(value ? 'common.yes' : 'common.no')
  if (Array.isArray(value)) {
    if (!value.length) return '—'
    if (key === 'fushat' || key === 'sugjerime_ai') return value.map((name) => fieldLabel(t, name)).join(', ')
    return value.map((item) => (item !== null && typeof item === 'object' ? (item.neni ?? item.emri ?? JSON.stringify(item)) : item)).join(', ')
  }
  if (typeof value === 'object') return auditValues(value)
  const own = ENTITY_VALUE_KEYS[entity]?.[key]
  if (own) return t(`${own}.${value}`, { defaultValue: String(value) })
  if (key === 'status' && PV_STATUSES.includes(value)) return t(`procesverbal.status.${value}`, { defaultValue: value })
  const prefix = VALUE_KEYS[key]
  return prefix ? t(`${prefix}.${value}`, { defaultValue: String(value) }) : String(value)
}

/** The audit details as [{ key, label, text }] (empty when nothing was recorded); `entity` is the row's entiteti. */
export function auditDetails(t, value, entity) {
  if (value === null || value === undefined) return []
  if (typeof value !== 'object' || Array.isArray(value)) return [{ key: '', label: '', text: valueText(t, '', value, entity) }]
  return Object.entries(value).map(([key, v]) => ({ key, label: fieldLabel(t, key), text: valueText(t, key, v, entity) }))
}

// STEP 27: a field's problem shown under it when the field is left (the server still decides).
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
export function userFieldError(field, value) {
  const text = (value ?? '').trim()
  if (field === 'emri' || field === 'mbiemri') return text.length >= 2 ? '' : text ? 'validation.name' : 'validation.required'
  if (field === 'email') return !text ? 'validation.required' : EMAIL_RE.test(text) ? '' : 'validation.email'
  if (field === 'password') return value.length >= 8 ? '' : value ? 'admin.passwordHint' : 'validation.required'
  return ''
}

/** Users whose name or email contains the search text (case ignored). */
export function matchUsers(users, query) {
  const needle = query.trim().toLowerCase()
  if (!needle) return users
  return users.filter((u) => `${u.emri} ${u.mbiemri} ${u.email}`.toLowerCase().includes(needle))
}
