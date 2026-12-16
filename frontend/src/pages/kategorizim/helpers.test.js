import { describe, expect, it } from 'vitest'
import {
  aiChoice,
  formatConfidence,
  initialChoice,
  inspectorSteps,
  isCorrection,
  orderSubcategories,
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
  it('starts from the AI proposal', () => {
    expect(initialChoice({ ai: AI, kategori_id: null, urgjenca: null, shkallezim_nivel: null })).toEqual({
      kategori_id: 3,
      urgjenca: 'e_larte',
      shkallezim_nivel: 1,
    })
  })

  it('prefers values already saved by the inspector', () => {
    expect(initialChoice({ ai: AI, kategori_id: 2, urgjenca: 'e_ulet', shkallezim_nivel: 3 })).toEqual({
      kategori_id: 2,
      urgjenca: 'e_ulet',
      shkallezim_nivel: 3,
    })
  })

  it('has safe defaults when the AI failed or never ran', () => {
    const empty = { kategori_id: null, urgjenca: null, shkallezim_nivel: null }
    expect(initialChoice({ ...empty, ai: null })).toEqual({ kategori_id: null, urgjenca: 'mesme', shkallezim_nivel: 1 })
    expect(initialChoice({ ...empty, ai: { deshtoi: true } }).kategori_id).toBeNull()
  })
})

describe('aiChoice and isCorrection', () => {
  const detail = { ai: AI }

  it('resets to the AI proposal but keeps the escalation level', () => {
    expect(aiChoice(detail, { kategori_id: 1, urgjenca: 'mesme', shkallezim_nivel: 2 })).toEqual({
      kategori_id: 3,
      urgjenca: 'e_larte',
      shkallezim_nivel: 2,
    })
    expect(aiChoice({ ai: null }, {})).toBeNull()
  })

  it('notices when the inspector changes the category or urgency', () => {
    expect(isCorrection(detail, { kategori_id: 3, urgjenca: 'e_larte' })).toBe(false)
    expect(isCorrection(detail, { kategori_id: 1, urgjenca: 'e_larte' })).toBe(true)
    expect(isCorrection(detail, { kategori_id: 3, urgjenca: 'mesme' })).toBe(true)
    expect(isCorrection({ ai: null }, { kategori_id: 1 })).toBe(false)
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
