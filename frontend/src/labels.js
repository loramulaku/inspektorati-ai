/* Fixed label sets (subcategories, statuses, roles, urgency, …) → translation keys.
   The backend sends stable codes (or, for subcategories, the seeded Albanian
   name); the screen shows the translation in the chosen language. */

// The 13 subcategories of "Shërbime Publike" (migration 0003), by their stored name.
export const SUBCATEGORY_KEYS = {
  'Ujë & Kanalizim': 'uje',
  'Mbeturina & Pastërti': 'mbeturina',
  'Rrugë & Trotuar / Gërmime': 'rruge',
  'Gjelbërim & Parqe': 'gjelberim',
  'Kafshë & Qarkullim': 'kafshe',
  Parkim: 'parkim',
  'Transport publik': 'transport',
  'Reklama & Dekor': 'reklama',
  Varreza: 'varreza',
  'Ngrohje qendrore': 'ngrohje',
  'Ndriçim publik': 'ndricim',
  Tregje: 'tregje',
  'Të tjera': 'tjera',
  'Shërbime Publike': 'sektori',
}

/** Translated subcategory (or sector) name; unknown names are shown as they are. */
export function subcategoryLabel(t, name) {
  if (!name) return ''
  const key = SUBCATEGORY_KEYS[name]
  return key ? t(`subcategories.${key}`) : name
}

/** Translated one-line description of a subcategory. */
export function subcategoryDescription(t, name, fallback = '') {
  const key = SUBCATEGORY_KEYS[name]
  return key && key !== 'sektori' ? t(`subcategoryDescriptions.${key}`) : fallback
}

/** Staff wording of a status (unknown codes are shown as they are). */
export function statusLabel(t, status) {
  return t(`status.${status}`, { defaultValue: status })
}

/** A validation message: an i18n key, or { key, ...params } (see kerkese/validation.js). */
export function messageText(t, message) {
  if (!message) return ''
  return typeof message === 'string' ? t(message) : t(message.key, message)
}
