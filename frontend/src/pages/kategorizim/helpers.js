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

/** What the categorization pre-selects: the saved subcategory, else the AI's proposal. STEP 41: urgency and
    escalation step are no longer part of it ("Kompetenca & shkallëzimi" is the assigned inspector's choice). */
export function initialChoice(detail) {
  const ai = detail.ai && !detail.ai.deshtoi ? detail.ai : null
  return { kategori_id: detail.kategori_id ?? ai?.kategori_id_propozuar ?? null }
}

/** The AI's proposal as a choice (for the "Ndrysho" reset), or null without AI. */
export function aiChoice(detail) {
  const ai = detail.ai && !detail.ai.deshtoi ? detail.ai : null
  if (!ai) return null
  return { kategori_id: ai.kategori_id_propozuar }
}

/** True when the chosen subcategory differs from what the AI proposed. */
export function isCorrection(detail, choice) {
  const ai = detail.ai && !detail.ai.deshtoi ? detail.ai : null
  if (!ai) return false
  return choice.kategori_id !== ai.kategori_id_propozuar
}

/* STEP 41: "Kompetenca & shkallëzimi" — the team inspector's choice on the assigned request. */

/** What the card pre-selects: the inspector's saved choice; before it, the request's values (e.g. the AI's
    urgency), else the system's suggestion. */
export function kompetencaDefaults(kompetenca) {
  if (!kompetenca) return { urgjenca: 'mesme', shkallezim_nivel: 1 }
  const suggestion = kompetenca.propozimi ?? {}
  return {
    urgjenca: kompetenca.urgjenca ?? suggestion.urgjenca ?? 'mesme',
    shkallezim_nivel: kompetenca.shkallezim_nivel ?? suggestion.shkallezim_nivel ?? 1,
  }
}

/** True when two choices have the same urgency and step. */
export function sameChoice(a, b) {
  return Boolean(a && b) && a.urgjenca === b.urgjenca && a.shkallezim_nivel === b.shkallezim_nivel
}

/** The suggestion's reasons as translation keys + params (competence.reason.*). */
export function kompetencaReasons(suggestion) {
  if (!suggestion) return []
  const urgency = suggestion.arsyeja_urgjences ?? {}
  const step = suggestion.arsyeja_nivelit ?? {}
  return [
    urgency.kodi === 'ai'
      ? { key: 'competence.reason.ai', params: { value: suggestion.urgjenca, confidence: formatConfidence(urgency.besueshmeria) } }
      : { key: 'competence.reason.default', params: { value: suggestion.urgjenca } },
    step.kodi === 'perseritje'
      ? { key: 'competence.reason.repeat', params: { step: suggestion.shkallezim_nivel, before: step.masa_para } }
      : { key: 'competence.reason.firstTime', params: { step: suggestion.shkallezim_nivel } },
  ]
}

/** What a read-only card shows: only the saved values (nothing preselected from a suggestion). */
export function savedKompetenca(kompetenca) {
  return { urgjenca: kompetenca?.urgjenca ?? null, shkallezim_nivel: kompetenca?.shkallezim_nivel ?? null }
}

/** The list badge of an assigned, active request: {chosen, nivel} — chosen by the inspector, or a step the request
    already had (an earlier categorization; nivel null = none yet); null for one not assigned / cancelled. */
export function escalationBadge(item) {
  if (!item || OPEN_STATUSES.includes(item.status) || item.status === 'anuluar') return null
  return { chosen: Boolean(item.kompetenca_zgjedhur && item.shkallezim_nivel), nivel: item.shkallezim_nivel ?? null }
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
