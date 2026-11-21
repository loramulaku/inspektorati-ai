/* Pure helpers for the procesverbal editor (tested with Vitest). */

export const INSPECTION_TYPES = ['e_rregullt', 'sipas_ankeses', 'rikontroll', 'e_jashtezakonshme']
export const DEVIATIONS = ['interesi_publik', 'shendeti_publik', 'siguria_publike', 'mjedisi']
export const AUTOSAVE_DELAY_MS = 1500

/** The fields the editor sends back (everything the inspector can change). */
export const EDITABLE_FIELDS = [
  'numri_references', 'data_fillimit', 'ora_fillimit', 'subjekti', 'udhehequr_nga', 'adresa', 'inspektoret', 'bazat',
  'lloji_inspektimit', 'me_miratim', 'arsyeja_pa_miratim', 'pranimi_refuzuar', 'munguar_perfaqesuesi',
  'miratimi_fizikisht', 'devijimi_arsyeja', 'devijimi_shenim', 'objekti_inspektuar', 'mostrat', 'gjetjet',
  'pretendimet_subjektit', 'verejtjet_subjektit', 'masa_id', 'vendimi_detaje', 'vendimi_nr_katalogut', 'vendimi_neni',
  'vendimi_gjoba', 'vendimi_duhet_verifikuar', 'data_perfundimit', 'ora_perfundimit',
]

/** "09:30:00" → "09:30" (the value of <input type="time">). */
export function shortTime(value) {
  return value ? value.slice(0, 5) : ''
}

/** The editor's form state from the API's procesverbal (bazat as ids, empty values as ''). */
export function toForm(pv) {
  const form = {}
  for (const field of EDITABLE_FIELDS) {
    const value = pv[field]
    if (field === 'bazat') form.bazat = (value ?? []).map((b) => b.id)
    else if (field === 'inspektoret') form.inspektoret = (value ?? []).map((r) => ({ ...r }))
    else if (field.startsWith('ora_')) form[field] = shortTime(value)
    else if (typeof value === 'boolean') form[field] = value
    else form[field] = value ?? ''
  }
  return form
}

/** The JSON value the API expects for one field ('' → null, ids → numbers). */
export function toApi(field, value) {
  if (field === 'inspektoret') {
    return value.map((r) => ({
      inspektori_id: r.inspektori_id ?? null,
      emri_plote: (r.emri_plote ?? '').trim(),
      nr_karteles: (r.nr_karteles ?? '').trim() || null,
      email: (r.email ?? '').trim() || null,
      telefoni: (r.telefoni ?? '').trim() || null,
    }))
  }
  if (field === 'bazat') return value.map(Number)
  if (field === 'masa_id' || field === 'vendimi_nr_katalogut') return value === '' || value === null ? null : Number(value)
  if (typeof value === 'boolean') return value
  return value === '' ? null : value
}

/** Only what changed since the last save: {field: apiValue}. Autosave sends just this. */
export function changedFields(saved, current) {
  const changes = {}
  for (const field of EDITABLE_FIELDS) {
    if (JSON.stringify(saved[field]) !== JSON.stringify(current[field])) changes[field] = toApi(field, current[field])
  }
  return changes
}

/** True while a field still holds what the AI suggested (the "Sugjerim i AI" badge). */
export function isAiSuggestion(pv, form, field) {
  const fields = pv?.ai_sugjerime?.fushat
  if (!fields || !(field in fields)) return false
  const suggested = fields[field]
  const value = form[field]
  if (typeof suggested === 'number') return Number(value) === suggested
  return value === suggested
}

/** A new acting-inspector row from an inspector of the options list (profile defaults). */
export function inspectorRow(inspector) {
  return {
    inspektori_id: inspector.id,
    emri_plote: `${inspector.emri} ${inspector.mbiemri}`,
    nr_karteles: inspector.nr_karteles ?? '',
    email: inspector.email ?? '',
    telefoni: inspector.telefoni ?? '',
  }
}

/** Inspectors that can still be added (not already acting). */
export function addableInspectors(options, rows) {
  const taken = new Set(rows.map((r) => r.inspektori_id).filter(Boolean))
  return options.filter((i) => !taken.has(i.id))
}

/** Toggle an id in a multi-select list. */
export function toggleId(ids, id) {
  return ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]
}
