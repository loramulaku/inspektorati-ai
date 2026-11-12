/* Pure helpers for the "Kategorizimi & verifikimi" screen (tested with Vitest). */

// Labels are translated: urgency.<value>, escalation.<nivel>, status.<status>.
export const URGJENCAT = [
  { value: 'e_ulet', tone: 'neutral' },
  { value: 'mesme', tone: 'amber' },
  { value: 'e_larte', tone: 'red' },
]

export const URGJENCA = Object.fromEntries(URGJENCAT.map((u) => [u.value, u]))

// The legal escalation ladder (design spec 6.7).
export const SHKALLEZIMI = [1, 2, 3, 4]

export const STATUS_TONE = {
  e_re: 'teal',
  kategorizuar: 'amber',
  per_caktim: 'amber',
  caktuar: 'green',
  anuluar: 'neutral',
}

// Until the director assigns it, the categorization may still change here.
export const OPEN_STATUSES = ['e_re', 'per_caktim']

/** 0.94 → "94%"; no value → "—". */
export function formatConfidence(value) {
  if (value === null || value === undefined) return '—'
  return `${Math.round(value * 100)}%`
}

/** The AI's proposed subcategory first, the others in their usual order. */
export function orderSubcategories(subcategories, proposedId) {
  const proposed = subcategories.filter((s) => s.id === proposedId)
  return [...proposed, ...subcategories.filter((s) => s.id !== proposedId)]
}

/** What the screen pre-selects: saved values, else the AI's proposal, else defaults. */
export function initialChoice(detail) {
  const ai = detail.ai && !detail.ai.deshtoi ? detail.ai : null
  return {
    kategori_id: detail.kategori_id ?? ai?.kategori_id_propozuar ?? null,
    urgjenca: detail.urgjenca ?? ai?.urgjenca_propozuar ?? 'mesme',
    shkallezim_nivel: detail.shkallezim_nivel ?? 1,
  }
}

/** The AI's proposal as a choice (for the "Ndrysho" reset), or null without AI. */
export function aiChoice(detail, current) {
  const ai = detail.ai && !detail.ai.deshtoi ? detail.ai : null
  if (!ai) return null
  return {
    kategori_id: ai.kategori_id_propozuar,
    urgjenca: ai.urgjenca_propozuar ?? 'mesme',
    shkallezim_nivel: current.shkallezim_nivel,
  }
}

/** True when the inspector's choice differs from what the AI proposed. */
export function isCorrection(detail, choice) {
  const ai = detail.ai && !detail.ai.deshtoi ? detail.ai : null
  if (!ai) return false
  return choice.kategori_id !== ai.kategori_id_propozuar || choice.urgjenca !== ai.urgjenca_propozuar
}

/** State of an escalation step relative to the chosen level (spec 6.7). */
export function stepState(nivel, chosen) {
  if (nivel < chosen) return 'done'
  if (nivel === chosen) return 'current'
  return 'upcoming'
}
