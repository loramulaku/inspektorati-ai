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

/* STEP 27: ONE colour per status everywhere (staff and public pages):
   amber = waiting for someone, teal = in progress, green = done / fine, red = a problem,
   neutral = cancelled / not active. The wording comes from i18n, never the raw code. */
export const STATUS_TONES = {
  // a request's status (status.<code> on staff pages, publicStatus.<code> on the public ones)
  kerkesa: {
    e_re: 'amber', kategorizuar: 'amber', per_caktim: 'amber',
    caktuar: 'teal', ne_terren: 'teal', procesverbal: 'teal', vendim_propozuar: 'teal',
    vendim_miratuar: 'teal', mase_aktive: 'teal', riinspektim: 'teal', ankese: 'teal',
    mbyllur: 'green', anuluar: 'neutral',
  },
  // a procesverbal (procesverbal.status.<code>)
  procesverbal: { draft: 'amber', perfunduar: 'green' },
  // the result in the register (register.results.<code>)
  rezultati: { ne_proces: 'teal', miratuar: 'green', refuzuar: 'red', hedhur_poshte: 'neutral', pezulluar: 'amber' },
  // a work report (reports.status.<code>, STEP 30)
  raport: { draft: 'amber', derguar: 'teal', pranuar: 'green', kthyer: 'red', pa_dorezuar: 'neutral' },
}

/** The badge colour of a status of the given kind (neutral when unknown). */
export function statusTone(kind, code) {
  return STATUS_TONES[kind]?.[code] ?? 'neutral'
}
