import { describe, expect, it } from 'vitest'
import {
  aiChoice,
  escalationBadge,
  formatConfidence,
  initialChoice,
  inspectorSteps,
  isCorrection,
  kompetencaDefaults,
  kompetencaReasons,
  orderSubcategories,
  sameChoice,
  savedKompetenca,
  showsInspectorSteps,
  stepState,
} from './helpers'

const AI = {
  deshtoi: false,
  kategori_id_propozuar: 3,
  urgjenca_propozuar: 'e_larte',
  besueshmeria: 0.94,
}
const SUBS = [1, 2, 3, 4].map((id) => ({ id, emri: `K${id}` }))

describe('formatConfidence', () => {
  it('shows a whole percentage', () => {
    expect(formatConfidence(0.94)).toBe('94%')
    expect(formatConfidence(0.955)).toBe('96%')
    expect(formatConfidence(1)).toBe('100%')
    expect(formatConfidence(null)).toBe('—')
  })
})

describe('orderSubcategories', () => {
  it('puts the AI proposal first and keeps the rest in order', () => {
    expect(orderSubcategories(SUBS, 3).map((s) => s.id)).toEqual([3, 1, 2, 4])
    expect(orderSubcategories(SUBS, null).map((s) => s.id)).toEqual([1, 2, 3, 4])
  })
})

describe('initialChoice', () => {
  it('starts from the AI proposal: the subcategory only (STEP 41)', () => {
    expect(initialChoice({ ai: AI, kategori_id: null, urgjenca: null, shkallezim_nivel: null })).toEqual({ kategori_id: 3 })
  })

  it('prefers the subcategory already saved', () => {
    expect(initialChoice({ ai: AI, kategori_id: 2, urgjenca: 'e_ulet', shkallezim_nivel: 3 })).toEqual({ kategori_id: 2 })
  })

  it('has a safe default when the AI failed or never ran', () => {
    expect(initialChoice({ kategori_id: null, ai: null })).toEqual({ kategori_id: null })
    expect(initialChoice({ kategori_id: null, ai: { deshtoi: true } }).kategori_id).toBeNull()
  })
})

describe('aiChoice and isCorrection', () => {
  const detail = { ai: AI }

  it('resets to the AI subcategory', () => {
    expect(aiChoice(detail)).toEqual({ kategori_id: 3 })
    expect(aiChoice({ ai: null })).toBeNull()
  })

  it('notices when the subcategory differs from the AI (urgency is the inspector\'s own choice now)', () => {
    expect(isCorrection(detail, { kategori_id: 3 })).toBe(false)
    expect(isCorrection(detail, { kategori_id: 1 })).toBe(true)
    expect(isCorrection({ ai: null }, { kategori_id: 1 })).toBe(false)
  })
})

describe('"Kompetenca & shkallëzimi" (STEP 41)', () => {
  const suggestion = {
    urgjenca: 'e_larte', shkallezim_nivel: 1,
    arsyeja_urgjences: { kodi: 'ai', besueshmeria: 0.94 }, arsyeja_nivelit: { kodi: 'hera_pare' },
  }

  it('preselects the saved choice, else the request\'s values, else the suggestion', () => {
    expect(kompetencaDefaults({ urgjenca: 'e_ulet', shkallezim_nivel: 3, propozimi: suggestion })).toEqual({ urgjenca: 'e_ulet', shkallezim_nivel: 3 })
    expect(kompetencaDefaults({ urgjenca: 'mesme', shkallezim_nivel: null, propozimi: suggestion })).toEqual({ urgjenca: 'mesme', shkallezim_nivel: 1 })
    expect(kompetencaDefaults({ urgjenca: null, shkallezim_nivel: null, propozimi: suggestion })).toEqual({ urgjenca: 'e_larte', shkallezim_nivel: 1 })
    expect(kompetencaDefaults(null)).toEqual({ urgjenca: 'mesme', shkallezim_nivel: 1 })
  })

  it('a read-only card shows only what is saved', () => {
    expect(savedKompetenca({ urgjenca: 'mesme', shkallezim_nivel: null, propozimi: suggestion })).toEqual({ urgjenca: 'mesme', shkallezim_nivel: null })
    expect(savedKompetenca(null)).toEqual({ urgjenca: null, shkallezim_nivel: null })
  })

  it('compares two choices', () => {
    expect(sameChoice({ urgjenca: 'mesme', shkallezim_nivel: 2 }, { urgjenca: 'mesme', shkallezim_nivel: 2, x: 1 })).toBe(true)
    expect(sameChoice({ urgjenca: 'mesme', shkallezim_nivel: 2 }, { urgjenca: 'mesme', shkallezim_nivel: 3 })).toBe(false)
    expect(sameChoice(null, { urgjenca: 'mesme', shkallezim_nivel: 2 })).toBe(false)
  })

  it('explains the suggestion: the AI\'s urgency or the default, a first case or the next step', () => {
    expect(kompetencaReasons(suggestion)).toEqual([
      { key: 'competence.reason.ai', params: { value: 'e_larte', confidence: '94%' } },
      { key: 'competence.reason.firstTime', params: { step: 1 } },
    ])
    expect(kompetencaReasons({ urgjenca: 'mesme', shkallezim_nivel: 3, arsyeja_urgjences: { kodi: 'parazgjedhur' }, arsyeja_nivelit: { kodi: 'perseritje', masa_para: 2 } })).toEqual([
      { key: 'competence.reason.default', params: { value: 'mesme' } },
      { key: 'competence.reason.repeat', params: { step: 3, before: 2 } },
    ])
    expect(kompetencaReasons(null)).toEqual([])
  })

  it('badges an assigned request with its chosen step', () => {
    expect(escalationBadge({ status: 'caktuar', kompetenca_zgjedhur: true, shkallezim_nivel: 4 })).toEqual({ chosen: true, nivel: 4 })
    expect(escalationBadge({ status: 'caktuar', kompetenca_zgjedhur: false, shkallezim_nivel: 2 })).toEqual({ chosen: false, nivel: 2 })
    expect(escalationBadge({ status: 'caktuar', kompetenca_zgjedhur: false, shkallezim_nivel: null })).toEqual({ chosen: false, nivel: null })
    expect(escalationBadge({ status: 'per_caktim', kompetenca_zgjedhur: false })).toBeNull()
    expect(escalationBadge({ status: 'anuluar', kompetenca_zgjedhur: true, shkallezim_nivel: 1 })).toBeNull()
  })
})

describe('stepState', () => {
  it('marks steps before, at and after the chosen level', () => {
    expect([1, 2, 3, 4].map((n) => stepState(n, 2))).toEqual(['done', 'current', 'upcoming', 'upcoming'])
  })
})

describe('inspectorSteps (STEP 27)', () => {
  const states = (detail) => inspectorSteps(detail).map((s) => `${s.step}:${s.state}`)

  it('highlights the articles first, then the procesverbal, then its confirmation', () => {
    expect(states({ nenet_konfirmuara: [] })).toEqual(['nenet:current', 'procesverbal:upcoming', 'perfundimi:upcoming'])
    expect(states({ nenet_konfirmuara: [{ nr_katalogut: 120 }, { nr_katalogut: 7 }] })).toEqual(['nenet:done', 'procesverbal:current', 'perfundimi:upcoming'])
    expect(states({ nenet_konfirmuara: [{ nr_katalogut: 120 }, { nr_katalogut: 7 }], procesverbal_id: 5, procesverbal_status: 'draft' }))
      .toEqual(['nenet:done', 'procesverbal:done', 'perfundimi:current'])
    expect(states({ nenet_konfirmuara: [{ nr_katalogut: 120 }], procesverbal_id: 5, procesverbal_status: 'perfunduar' }))
      .toEqual(['nenet:done', 'procesverbal:done', 'perfundimi:done'])
  })

  it('keeps the first step not done as the current one, even if a later one is done', () => {
    expect(states({ nenet_konfirmuara: [], procesverbal_id: 5, procesverbal_status: 'draft' }))
      .toEqual(['nenet:current', 'procesverbal:done', 'perfundimi:upcoming'])
  })

  it('is shown only once the case has an inspector and is not cancelled', () => {
    expect(showsInspectorSteps({ inspektori: { id: 1 }, status: 'caktuar' })).toBe(true)
    expect(showsInspectorSteps({ inspektori: null, status: 'per_caktim' })).toBe(false)
    expect(showsInspectorSteps({ inspektori: { id: 1 }, status: 'anuluar' })).toBe(false)
  })
})
