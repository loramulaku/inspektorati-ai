import { STATUS_TONES } from '../../labels'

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

// STEP 27: the one colour map of every request status (labels.js)
export const STATUS_TONE = STATUS_TONES.kerkesa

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

/* STEP 27: the inspector's steps on an assigned case — 1. Gjej dhe konfirmo nenin, 2. Procesverbal,
   3. Konfirmo përfundimin. Each is done / current (the first one not done) / upcoming. */
export const INSPECTOR_STEPS = ['nenet', 'procesverbal', 'perfundimi']

export function inspectorSteps(detail) {
  const done = {
    nenet: (detail.nenet_konfirmuara ?? []).length > 0,
    procesverbal: Boolean(detail.procesverbal_id),
    perfundimi: detail.procesverbal_status === 'perfunduar',
  }
  const current = INSPECTOR_STEPS.find((step) => !done[step]) ?? null
  return INSPECTOR_STEPS.map((step) => ({ step, state: done[step] ? 'done' : step === current ? 'current' : 'upcoming' }))
}

/** The steps are shown once the case is assigned (not while it waits, not when cancelled). */
export function showsInspectorSteps(detail) {
  return Boolean(detail.inspektori) && !OPEN_STATUSES.includes(detail.status) && detail.status !== 'anuluar'
}
