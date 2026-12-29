import { describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import {
  EDITABLE_FIELDS,
  OTHER_REASON,
  addableInspectors,
  byId,
  changedFields,
  deviationChange,
  deviationChoice,
  inspectorRow,
  isAiSuggestion,
  isVoluntary,
  measureChange,
  refusalChange,
  shortTime,
  toApi,
  toForm,
  toggleId,
  viewerUrl,
  TYPE_BOX_FIELDS,
  typeBoxStatus,
} from './helpers'

const PV = {
  numri_references: null,
  data_fillimit: '2026-11-13',
  ora_fillimit: '09:30:00',
  subjekti: 'Ndriçimi publik',
  udhehequr_nga: null,
  adresa: 'Rruga Dëshmorët',
  inspektoret: [{ inspektori_id: 2, emri_plote: 'Blerim K', nr_karteles: 'K-1', email: 'b@x.com', telefoni: null, vullnetar: false }],
  bazat: [{ id: 7, titulli: 'Ligji', attachment_id: 3 }],
  lloji_inspektimit_id: 3,
  lloji_inspektimit: { id: 3, titulli: 'Inspektim sipas ankesës/parashtresës', pershkrimi: null, attachment_id: null },
  me_miratim: true,
  arsyeja_pa_miratim: null,
  pranimi_refuzuar: false,
  pranimi_refuzuar_pershkrimi: null,
  munguar_perfaqesuesi: false,
  miratimi_fizikisht: false,
  devijimi_arsyeja_id: null,
  devijimi_arsyeja: null,
  devijimi_tjeter: null,
  objekti_inspektuar: 'Ndriçimi publik, Rruga Dëshmorët',
  mostrat: [{ id: 5, emri: 'Dokumentacion', aktiv: true }],
  gjetjet: 'Përmbledhja.',
  pretendimet_subjektit: null,
  verejtjet_subjektit: null,
  masa_id: 2,
  masa_data: null,
  masa_emri_dates: null,
  vendimi_detaje: null,
  nenet: [{ nr_katalogut: 120, neni: 'Neni 64', shkelja: 'Moskujdesi për ndriçimin', konfirmuar_nga: null, konfirmuar_at: '2026-11-23T10:00:00' }],
  data_perfundimit: null,
  ora_perfundimit: null,
  ai_sugjerime: { fushat: { objekti_inspektuar: 'Ndriçimi publik, Rruga Dëshmorët' } },
}

describe('toForm', () => {
  it('turns the API procesverbal into form state', () => {
    const form = toForm(PV)
    expect(Object.keys(form).sort()).toEqual([...EDITABLE_FIELDS].sort())
    expect(form.bazat).toEqual([7])
    expect(form.mostrat).toEqual([5])
    expect(form.lloji_inspektimit_id).toBe('3') // dropdown values are strings
    expect(form.devijimi_arsyeja_id).toBe('')
    expect(form.masa_id).toBe('2')
    expect(form.masa_data).toBe('')
    expect(form.ora_fillimit).toBe('09:30')
    expect(form.ora_perfundimit).toBe('')
    expect(form.numri_references).toBe('')
    expect(form.me_miratim).toBe(true)
    expect(form.inspektoret).not.toBe(PV.inspektoret) // a copy, safe to edit
    expect('devijimi_shenim' in form).toBe(false) // removed in STEP 23
    for (const field of ['vendimi_gjoba', 'vendimi_duhet_verifikuar', 'vendimi_neni', 'vendimi_nr_katalogut', 'nenet']) {
      expect(field in form, field).toBe(false) // STEP 24: no penalty / article field; the articles are read-only
    }
  })
})

describe('changedFields (autosave sends only what changed)', () => {
  it('is empty when nothing changed', () => {
    const form = toForm(PV)
    expect(changedFields(form, { ...form })).toEqual({})
  })

  it('returns the changed fields as API values', () => {
    const saved = toForm(PV)
    const current = { ...saved, numri_references: 'REF-1', masa_id: '4', masa_data: '2026-12-01', bazat: [7, 9], mostrat: [5, 6], me_miratim: false }
    expect(changedFields(saved, current)).toEqual({
      numri_references: 'REF-1', masa_id: 4, masa_data: '2026-12-01', bazat: [7, 9], mostrat: [5, 6], me_miratim: false,
    })
  })

  it('sends the dropdown ids as numbers and an empty pick as null', () => {
    const saved = toForm(PV)
    expect(changedFields(saved, { ...saved, lloji_inspektimit_id: '6', devijimi_arsyeja_id: '2' })).toEqual({
      lloji_inspektimit_id: 6, devijimi_arsyeja_id: 2,
    })
    expect(changedFields(saved, { ...saved, lloji_inspektimit_id: '' })).toEqual({ lloji_inspektimit_id: null })
  })

  it('clears a field with null and sends inspector rows trimmed (never the voluntary flag)', () => {
    const saved = toForm(PV)
    const current = {
      ...saved,
      gjetjet: '',
      inspektoret: [{ inspektori_id: 2, emri_plote: ' Blerim K ', nr_karteles: ' ', email: 'b@x.com', telefoni: '', vullnetar: true }],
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
    expect(toApi('lloji_inspektimit_id', '6')).toBe(6)
    expect(toApi('bazat', ['3', 4])).toEqual([3, 4])
    expect(toApi('mostrat', ['1', 2])).toEqual([1, 2])
    expect(toApi('masa_data', '')).toBeNull()
    expect(toApi('ora_fillimit', '')).toBeNull()
    expect(toApi('pranimi_refuzuar', false)).toBe(false)
  })
})

describe('isAiSuggestion', () => {
  it('marks a field while it still holds the AI value', () => {
    const form = toForm(PV)
    expect(isAiSuggestion(PV, form, 'objekti_inspektuar')).toBe(true)
    expect(isAiSuggestion(PV, { ...form, objekti_inspektuar: 'E ndryshuar' }, 'objekti_inspektuar')).toBe(false)
    expect(isAiSuggestion(PV, form, 'subjekti')).toBe(false) // a system default, not AI
    expect(isAiSuggestion({ ...PV, ai_sugjerime: null }, form, 'objekti_inspektuar')).toBe(false)
  })

  it('never marks the findings: they are the inspector\'s own text (STEP 24)', () => {
    expect(isAiSuggestion(PV, toForm(PV), 'gjetjet')).toBe(false)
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
  it('an inspector outside the case team is voluntary', () => {
    expect(isVoluntary({ inspektori_id: 5 }, [2, 3])).toBe(true)
    expect(isVoluntary({ inspektori_id: 2 }, [2, 3])).toBe(false)
    expect(isVoluntary({ inspektori_id: null, emri_plote: 'X' }, [2])).toBe(false)
  })
})

describe('the deviation dropdown and "Tjetër"', () => {
  it('shows a reason, "Tjetër" or nothing', () => {
    const form = toForm(PV)
    expect(deviationChoice(form, false)).toBe('')
    expect(deviationChoice({ ...form, devijimi_arsyeja_id: '2' }, false)).toBe('2')
    expect(deviationChoice({ ...form, devijimi_tjeter: 'Arsye tjetër' }, false)).toBe(OTHER_REASON)
    expect(deviationChoice(form, true)).toBe(OTHER_REASON) // chosen, text not written yet
  })
  it('a reason clears the free text; "Tjetër" clears the reason', () => {
    expect(deviationChange('2')).toEqual({ devijimi_arsyeja_id: '2', devijimi_tjeter: '' })
    expect(deviationChange(OTHER_REASON)).toEqual({ devijimi_arsyeja_id: '' })
  })
})

describe('a measure that asks for a date', () => {
  const masat = [{ id: 2, kerkon_date: false }, { id: 3, kerkon_date: true, emri_dates: 'Data e riinspektimit' }]
  it('keeps the date only for a measure that asks for one', () => {
    expect(measureChange(masat, '3')).toEqual({ masa_id: '3' })
    expect(measureChange(masat, '2')).toEqual({ masa_id: '2', masa_data: '' })
    expect(measureChange(masat, '')).toEqual({ masa_id: '', masa_data: '' })
    expect(byId(masat, '3').emri_dates).toBe('Data e riinspektimit')
    expect(byId(masat, 9)).toBeUndefined()
  })
})

describe('the refusal of the inspection (STEP 25)', () => {
  it('"Po" keeps the text field, "Jo" clears the refusal in words', () => {
    expect(refusalChange(true)).toEqual({ pranimi_refuzuar: true })
    expect(refusalChange(false)).toEqual({ pranimi_refuzuar: false, pranimi_refuzuar_pershkrimi: '' })
  })

  it('the refusal text is sent with the form: empty as null', () => {
    expect(EDITABLE_FIELDS).toContain('pranimi_refuzuar_pershkrimi')
    expect(toForm(PV).pranimi_refuzuar_pershkrimi).toBe('')
    const form = toForm(PV)
    expect(changedFields(form, { ...form, pranimi_refuzuar: true, pranimi_refuzuar_pershkrimi: 'Pronari refuzoi hyrjen.' }))
      .toEqual({ pranimi_refuzuar: true, pranimi_refuzuar_pershkrimi: 'Pronari refuzoi hyrjen.' })
    const refused = { ...form, pranimi_refuzuar: true, pranimi_refuzuar_pershkrimi: 'x' }
    expect(changedFields(refused, { ...refused, ...refusalChange(false) }))
      .toEqual({ pranimi_refuzuar: false, pranimi_refuzuar_pershkrimi: null })
  })
})

describe('small helpers', () => {
  it('shortTime and toggleId', () => {
    expect(shortTime('11:15:00')).toBe('11:15')
    expect(shortTime(null)).toBe('')
    expect(toggleId([1, 2], 2)).toEqual([1])
    expect(toggleId([1], 3)).toEqual([1, 3])
  })

  it('every field label exists in all three languages', () => {
    const keys = [...EDITABLE_FIELDS.map((f) => `procesverbal.fields.${f}`), 'procesverbal.fields.numri_serik']
    for (const key of keys) for (const lng of ['sq', 'en', 'sr']) expect(i18n.exists(key, { lng }), `${lng}: ${key}`).toBe(true)
  })

  it('the in-app viewer hides the PDF toolbar (no download button)', () => {
    expect(viewerUrl('blob:http://x/abc')).toBe('blob:http://x/abc#toolbar=0&navpanes=0')
  })

  it('the removed fields and actions are gone from every language', () => {
    const removed = [
      'procesverbal.fields.devijimi_shenim', 'procesverbal.types', 'procesverbal.deviations', // STEP 23
      'procesverbal.fields.vendimi_gjoba', 'procesverbal.fields.vendimi_duhet_verifikuar', 'procesverbal.fields.vendimi_neni',
      'procesverbal.fields.vendimi_nr_katalogut', 'procesverbal.penaltyUncertain', 'procesverbal.aiArticle',
      'procesverbal.downloadPdf', // STEP 24
    ]
    for (const lng of ['sq', 'en', 'sr']) {
      for (const key of removed) {
        expect(i18n.exists(key, { lng }), `${lng}: ${key}`).toBe(false)
      }
    }
  })
})

describe('the "Lloji dhe miratimi" badge (STEP 42)', () => {
  it('says what the box still needs, or how it was done', () => {
    expect(typeBoxStatus({ lloji_inspektimit_id: '', me_miratim: true })).toEqual({ key: 'waiting', tone: 'amber' })
    expect(typeBoxStatus({ lloji_inspektimit_id: '3', me_miratim: true })).toEqual({ key: 'approved', tone: 'green' })
    expect(typeBoxStatus({ lloji_inspektimit_id: '3', me_miratim: false, arsyeja_pa_miratim: '  ' }).key).toBe('reasonMissing')
    expect(typeBoxStatus({ lloji_inspektimit_id: '3', me_miratim: false, arsyeja_pa_miratim: 'Rrezik' }).key).toBe('withoutApproval')
  })

  it('the box\'s own "Ruaj" follows its fields only', () => {
    expect(TYPE_BOX_FIELDS).toContain('lloji_inspektimit_id')
    expect(TYPE_BOX_FIELDS).toContain('me_miratim')
    expect(TYPE_BOX_FIELDS).not.toContain('gjetjet')
  })
})
