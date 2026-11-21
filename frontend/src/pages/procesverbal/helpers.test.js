import { describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import {
  DEVIATIONS,
  EDITABLE_FIELDS,
  INSPECTION_TYPES,
  addableInspectors,
  changedFields,
  inspectorRow,
  isAiSuggestion,
  shortTime,
  toApi,
  toForm,
  toggleId,
} from './helpers'

const PV = {
  numri_references: null,
  data_fillimit: '2026-11-13',
  ora_fillimit: '09:30:00',
  subjekti: 'Ndriçimi publik',
  udhehequr_nga: null,
  adresa: 'Rruga Dëshmorët',
  inspektoret: [{ inspektori_id: 2, emri_plote: 'Blerim K', nr_karteles: 'K-1', email: 'b@x.com', telefoni: null }],
  bazat: [{ id: 7, titulli: 'Ligji', attachment_id: 3 }],
  lloji_inspektimit: 'sipas_ankeses',
  me_miratim: true,
  arsyeja_pa_miratim: null,
  pranimi_refuzuar: false,
  munguar_perfaqesuesi: false,
  miratimi_fizikisht: false,
  devijimi_arsyeja: null,
  devijimi_shenim: null,
  objekti_inspektuar: 'Ndriçimi publik, Rruga Dëshmorët',
  mostrat: null,
  gjetjet: 'Përmbledhja.',
  pretendimet_subjektit: null,
  verejtjet_subjektit: null,
  masa_id: 2,
  vendimi_detaje: null,
  vendimi_nr_katalogut: 120,
  vendimi_neni: 'Neni 12',
  vendimi_gjoba: '100 €',
  vendimi_duhet_verifikuar: true,
  data_perfundimit: null,
  ora_perfundimit: null,
  ai_sugjerime: { fushat: { gjetjet: 'Përmbledhja.', vendimi_nr_katalogut: 120, objekti_inspektuar: 'Ndriçimi publik, Rruga Dëshmorët' } },
}

describe('toForm', () => {
  it('turns the API procesverbal into form state', () => {
    const form = toForm(PV)
    expect(Object.keys(form).sort()).toEqual([...EDITABLE_FIELDS].sort())
    expect(form.bazat).toEqual([7])
    expect(form.ora_fillimit).toBe('09:30')
    expect(form.ora_perfundimit).toBe('')
    expect(form.numri_references).toBe('')
    expect(form.me_miratim).toBe(true)
    expect(form.inspektoret).not.toBe(PV.inspektoret) // a copy, safe to edit
  })
})

describe('changedFields (autosave sends only what changed)', () => {
  it('is empty when nothing changed', () => {
    const form = toForm(PV)
    expect(changedFields(form, { ...form })).toEqual({})
  })

  it('returns the changed fields as API values', () => {
    const saved = toForm(PV)
    const current = { ...saved, numri_references: 'REF-1', mostrat: '', masa_id: '4', bazat: [7, 9], me_miratim: false }
    expect(changedFields(saved, current)).toEqual({ numri_references: 'REF-1', masa_id: 4, bazat: [7, 9], me_miratim: false })
  })

  it('clears a field with null and sends inspector rows trimmed', () => {
    const saved = toForm(PV)
    const current = {
      ...saved,
      gjetjet: '',
      inspektoret: [{ inspektori_id: 2, emri_plote: ' Blerim K ', nr_karteles: ' ', email: 'b@x.com', telefoni: '' }],
    }
    expect(changedFields(saved, current)).toEqual({
      gjetjet: null,
      inspektoret: [{ inspektori_id: 2, emri_plote: 'Blerim K', nr_karteles: null, email: 'b@x.com', telefoni: null }],
    })
  })
})

describe('toApi', () => {
  it('converts values', () => {
    expect(toApi('masa_id', '')).toBeNull()
    expect(toApi('vendimi_nr_katalogut', '120')).toBe(120)
    expect(toApi('bazat', ['3', 4])).toEqual([3, 4])
    expect(toApi('ora_fillimit', '')).toBeNull()
    expect(toApi('pranimi_refuzuar', false)).toBe(false)
  })
})

describe('isAiSuggestion', () => {
  it('marks a field while it still holds the AI value', () => {
    const form = toForm(PV)
    expect(isAiSuggestion(PV, form, 'gjetjet')).toBe(true)
    expect(isAiSuggestion(PV, form, 'vendimi_nr_katalogut')).toBe(true)
    expect(isAiSuggestion(PV, { ...form, gjetjet: 'E ndryshuar' }, 'gjetjet')).toBe(false)
    expect(isAiSuggestion(PV, form, 'subjekti')).toBe(false) // a system default, not AI
    expect(isAiSuggestion({ ...PV, ai_sugjerime: null }, form, 'gjetjet')).toBe(false)
  })
})

describe('inspectors', () => {
  const options = [
    { id: 2, emri: 'Blerim', mbiemri: 'K', nr_karteles: 'K-1', email: 'b@x.com', telefoni: null },
    { id: 5, emri: 'Drita', mbiemri: 'G', nr_karteles: null, email: 'd@x.com', telefoni: '044' },
  ]
  it('offers only inspectors not already acting', () => {
    expect(addableInspectors(options, toForm(PV).inspektoret).map((i) => i.id)).toEqual([5])
  })
  it('builds a row with the profile defaults', () => {
    expect(inspectorRow(options[1])).toEqual({ inspektori_id: 5, emri_plote: 'Drita G', nr_karteles: '', email: 'd@x.com', telefoni: '044' })
  })
})

describe('small helpers', () => {
  it('shortTime and toggleId', () => {
    expect(shortTime('11:15:00')).toBe('11:15')
    expect(shortTime(null)).toBe('')
    expect(toggleId([1, 2], 2)).toEqual([1])
    expect(toggleId([1], 3)).toEqual([1, 3])
  })

  it('every dropdown value and field label exists in all three languages', () => {
    const keys = [
      ...INSPECTION_TYPES.map((v) => `procesverbal.types.${v}`),
      ...DEVIATIONS.map((v) => `procesverbal.deviations.${v}`),
      ...EDITABLE_FIELDS.map((f) => `procesverbal.fields.${f}`),
      'procesverbal.fields.numri_serik',
    ]
    for (const key of keys) for (const lng of ['sq', 'en', 'sr']) expect(i18n.exists(key, { lng }), `${lng}: ${key}`).toBe(true)
  })
})
