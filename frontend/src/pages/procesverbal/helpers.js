/* Pure helpers for the procesverbal editor (tested with Vitest). */

export const AUTOSAVE_DELAY_MS = 1500
/** The deviation dropdown's extra option: a reason outside the admin's list, written as free text. */
export const OTHER_REASON = 'tjeter'

/** The fields the editor sends back (everything the inspector can change). */
export const EDITABLE_FIELDS = [
  'numri_references', 'data_fillimit', 'ora_fillimit', 'subjekti', 'udhehequr_nga', 'adresa', 'inspektoret', 'bazat',
  'lloji_inspektimit_id', 'me_miratim', 'arsyeja_pa_miratim', 'pranimi_refuzuar', 'pranimi_refuzuar_pershkrimi',
  'munguar_perfaqesuesi', 'miratimi_fizikisht', 'devijimi_arsyeja_id', 'devijimi_tjeter', 'objekti_inspektuar', 'mostrat', 'gjetjet',
  'pretendimet_subjektit', 'verejtjet_subjektit', 'masa_id', 'masa_data', 'vendimi_detaje', 'data_perfundimit',
  'ora_perfundimit',
]
const ID_FIELDS = new Set(['masa_id', 'lloji_inspektimit_id', 'devijimi_arsyeja_id'])

/** "09:30:00" → "09:30" (the value of <input type="time">). */
export function shortTime(value) {
  return value ? value.slice(0, 5) : ''
}

/** The editor's form state from the API's procesverbal (bazat as ids, empty values as ''). */
export function toForm(pv) {
  const form = {}
  for (const field of EDITABLE_FIELDS) {
    const value = pv[field]
    if (field === 'bazat' || field === 'mostrat') form[field] = (value ?? []).map((b) => b.id)
    else if (field === 'inspektoret') form.inspektoret = (value ?? []).map((r) => ({ ...r }))
    else if (ID_FIELDS.has(field)) form[field] = value == null ? '' : String(value)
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
  if (field === 'bazat' || field === 'mostrat') return value.map(Number)
  if (ID_FIELDS.has(field)) return value === '' || value === null ? null : Number(value)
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

/** An acting inspector outside the case team took part voluntarily (the server stores the same flag). */
export function isVoluntary(row, teamIds) {
  return Boolean(row.inspektori_id) && !(teamIds ?? []).includes(row.inspektori_id)
}

/** The deviation dropdown's value: a reason id, OTHER_REASON (free text) or '' (no deviation). */
export function deviationChoice(form, otherChosen) {
  if (otherChosen || form.devijimi_tjeter) return OTHER_REASON
  return form.devijimi_arsyeja_id
}

/** The form fields a pick in the deviation dropdown sets (a reason clears the text and vice versa). */
export function deviationChange(value) {
  if (value === OTHER_REASON) return { devijimi_arsyeja_id: '' }
  return { devijimi_arsyeja_id: value, devijimi_tjeter: '' }
}

/** The form fields a measure pick sets: a measure that asks for no date clears the date. */
export function measureChange(masat, value) {
  const measure = masat.find((m) => String(m.id) === String(value))
  return measure?.kerkon_date ? { masa_id: value } : { masa_id: value, masa_data: '' }
}

/** The form fields the refusal toggle sets: "Jo" clears the refusal in words. */
export function refusalChange(value) {
  return value ? { pranimi_refuzuar: true } : { pranimi_refuzuar: false, pranimi_refuzuar_pershkrimi: '' }
}

/** The embedded viewer's address: the PDF without the viewer's toolbar (no download button). */
export function viewerUrl(blobUrl) {
  return `${blobUrl}#toolbar=0&navpanes=0`
}

/** The entry of a dropdown list by its (string or number) id, or undefined. */
export function byId(items, id) {
  return (items ?? []).find((item) => String(item.id) === String(id))
}

/** Toggle an id in a multi-select list. */
export function toggleId(ids, id) {
  return ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]
}

// STEP 42: the fields of the "Lloji dhe miratimi" box (its own "Ruaj" is active while one of them is unsaved)
export const TYPE_BOX_FIELDS = [
  'lloji_inspektimit_id', 'me_miratim', 'arsyeja_pa_miratim', 'pranimi_refuzuar', 'pranimi_refuzuar_pershkrimi',
  'munguar_perfaqesuesi', 'miratimi_fizikisht', 'devijimi_arsyeja_id', 'devijimi_tjeter',
]

/** STEP 42: the badge of "Lloji dhe miratimi" → {key, tone}: no type yet → waiting; without approval and no reason
    yet → reason missing; with approval → approved; without approval, with its reason → without approval. */
export function typeBoxStatus(form) {
  if (!form.lloji_inspektimit_id) return { key: 'waiting', tone: 'amber' }
  if (form.me_miratim) return { key: 'approved', tone: 'green' }
  if (!String(form.arsyeja_pa_miratim ?? '').trim()) return { key: 'reasonMissing', tone: 'amber' }
  return { key: 'withoutApproval', tone: 'neutral' }
}
