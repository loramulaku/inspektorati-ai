import { describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import { changedLabel, changedPaths, fieldTarget, patchBody, previewOf, setPath, toForm } from './helpers'
import { TEXTS, TEXT_BLOCKS, blockText, buildDocument, defaultTexts, ownTexts } from './tekst'

/* STEP 39: every paragraph of the fine decision is editable (its own wording of the fixed paragraphs), and an
   issued decision is corrected with the fields that differ (the server's tests check the same document in the
   PDF: test_vendim_gjobe_korrigjimi). */

const TEMPLATE = {
  prefiksi: '13',
  llogaria: '1000650310000041',
  dite_pagese: 15,
  dite_ankese: 8,
  baza_ligjore: 'Bazuar në nenet 44 dhe 83 të Ligjit … Inspektorati Komunal nxjerr këtë:',
  keshilla_juridike: 'Kundër këtij vendimi mund të ushtrohet ankesë brenda {dite_ankese} ditëve.',
  verejtja: 'Nëse gjoba paguhet brenda {dite_pagese} ditëve, paguan vetëm 50%.',
  shperndarja: ['1x1 Palës'],
}
const STANDARD = defaultTexts(TEMPLATE)
const V = {
  id: 7, statusi: 'leshuar', skenari: 'A', fillimi: 'detyre_zyrtare', nr_katalogut: 241, neni_ndeshkues: '168', shuma: 50,
  pala: { emri: 'Besnik', mbiemri: 'Hoxha', nr_personal: '1006543229', vendbanimi: 'Vushtrri', rruga: 'Dëshmorët' },
  automjeti: {}, arsyetimi: ['P1'], foto_bashkangjitur: true, data_vendimit: '2026-12-20', numri_shfaqur: '13 Nr.4',
  tekste: { andaj: 'Andaj, u vendos si më lart.' }, tekste_standarde: STANDARD,
}
const byId = (blocks) => Object.fromEntries(blocks.map((b) => [b.id, b]))

describe('the fixed paragraphs of a decision (STEP 39)', () => {
  it('the template words them until the decision does', () => {
    expect(TEXT_BLOCKS).toEqual(['baza', 'pika-fuqia', 'andaj', 'fletepagesa', 'foto', 'keshilla', 'verejtje'])
    expect(STANDARD.keshilla).toBe('Kundër këtij vendimi mund të ushtrohet ankesë brenda 8 ditëve.')
    expect(STANDARD['pika-fuqia']).toBe(TEXTS.inForce)
    const blocks = byId(buildDocument({ ...V, tekste: {} }, TEMPLATE))
    expect(blockText(blocks.andaj)).toBe(TEXTS.closing)
    expect(blocks.andaj.runs.some((r) => r.field)).toBe(false)
  })

  it("uses the decision's own words, clickable, the labels and styles kept", () => {
    const own = { baza: 'Baza e vet.', keshilla: 'Këshilla e vet.', verejtje: 'Vërejtja e vet.', fletepagesa: 'Fletëpagesa e vet.', foto: 'Fotot e veta.' }
    const blocks = byId(buildDocument({ ...V, tekste: own }, TEMPLATE))
    expect(blockText(blocks.baza)).toBe('Baza e vet.')
    expect(blocks.baza.runs[0].field).toBe('tekste.baza')
    expect(blockText(blocks.keshilla)).toBe(`${TEXTS.advice} Këshilla e vet.`)
    expect(blocks.keshilla.runs[0]).toMatchObject({ t: TEXTS.advice, b: true })
    expect(blockText(blocks.verejtje)).toBe(`${TEXTS.note} Vërejtja e vet.`)
    expect(blocks.fletepagesa.runs[0]).toMatchObject({ t: 'Fletëpagesa e vet.', i: true, u: true, field: 'tekste.fletepagesa' })
    expect(blockText(blocks.foto)).toBe('Fotot e veta.')
    // a blank own text is the template's again
    expect(blockText(byId(buildDocument({ ...V, tekste: { andaj: '  ' } }, TEMPLATE)).andaj)).toBe(TEXTS.closing)
  })

  it('an own text equal to the template is not its own', () => {
    expect(ownTexts({ andaj: TEXTS.closing, baza: 'X', verejtje: '', titulli: 'Y' }, STANDARD)).toEqual({ baza: 'X' })
  })
})

describe('editing the paragraphs in the form', () => {
  it('shows every paragraph, the own one or the template one', () => {
    const form = toForm(V)
    expect(form.tekste.andaj).toBe('Andaj, u vendos si më lart.')
    expect(form.tekste.baza).toBe(STANDARD.baza)
    expect(Object.keys(form.tekste)).toEqual(TEXT_BLOCKS)
  })

  it('sends a changed paragraph, and "" once it is the template text again', () => {
    let form = setPath(toForm(V), 'tekste.baza', 'Baza e re.')
    expect(patchBody(form, ['tekste.baza'], [], STANDARD)).toEqual({ tekste: { baza: 'Baza e re.' } })
    form = setPath(form, 'tekste.andaj', TEXTS.closing)
    expect(patchBody(form, ['tekste.andaj'], [], STANDARD)).toEqual({ tekste: { andaj: '' } })
    form = setPath(form, 'tekste.verejtje', '')
    expect(patchBody(form, ['tekste.verejtje'], [], STANDARD)).toEqual({ tekste: { verejtje: '' } })
  })

  it('the preview shows only the own texts; a click opens the texts section', () => {
    const form = setPath(toForm(V), 'tekste.baza', 'Baza e re.')
    expect(previewOf(V, form, []).tekste).toEqual({ baza: 'Baza e re.', andaj: 'Andaj, u vendos si më lart.' })
    expect(fieldTarget('tekste.andaj')).toEqual({ input: 'vg-tekste.andaj', section: 'seksioni-tekstet' })
  })
})

describe('"Korrigjo vendimin": the changed fields', () => {
  it('nothing changed → nothing to send', () => {
    expect(changedPaths(V, toForm(V))).toEqual([])
  })

  it('lists every changed field, nested, the reasoning as one', () => {
    let form = toForm(V)
    form = setPath(form, 'shuma', '100')
    form = setPath(form, 'pala.rruga', 'Skënderbeu')
    form = setPath(form, 'arsyetimi.0', 'P1 i korrigjuar')
    form = setPath(form, 'tekste.verejtje', 'Vërejtja e re.')
    const paths = changedPaths(V, form)
    expect(paths.sort()).toEqual(['arsyetimi', 'pala.rruga', 'shuma', 'tekste.verejtje'])
    expect(patchBody(form, paths, [[50, 100]], STANDARD)).toEqual({
      shuma: 100, pala: { rruga: 'Skënderbeu' }, arsyetimi: ['P1 i korrigjuar'], tekste: { verejtje: 'Vërejtja e re.' },
    })
  })

  it('names the changed fields in the history, in every language', async () => {
    for (const language of ['sq', 'en', 'sr']) {
      const t = i18n.getFixedT(language)
      for (const path of ['shuma', 'pala.rruga', 'automjeti.marka', 'arsyetimi', ...TEXT_BLOCKS.map((k) => `tekste.${k}`)]) {
        const label = changedLabel(t, path)
        expect(label, `${language}: ${path}`).not.toContain('fineDecision.')
      }
    }
  })
})
