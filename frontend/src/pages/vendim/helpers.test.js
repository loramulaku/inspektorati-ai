import { readFileSync, readdirSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import { fieldTarget, isSuggested, localDay, missingText, opensRegister, patchBody, pdfName, previewOf, rangesOf, reconcile, setPath, toForm } from './helpers'

const SAVED = {
  skenari: 'A', fillimi: 'detyre_zyrtare', nr_katalogut: 241, neni_ndeshkues: '168', shuma: 50,
  pala: { emri: 'Besnik', mbiemri: 'Hoxha' }, automjeti: {}, arsyetimi: ['P1', 'P2'], foto_bashkangjitur: true,
  sugjeruar: { 'pala.emri': 'Besnik', shuma: 50, 'arsyetimi.0': 'P1' },
}

describe('the fine decision form', () => {
  it('holds every field, the amount as text', () => {
    const form = toForm(SAVED)
    expect(form.shuma).toBe('50')
    expect(form.pala.emri).toBe('Besnik')
    expect(form.pala.nr_personal).toBe('')
    expect(form.automjeti.vin).toBe('')
    expect(form.numri_manual).toBe(false)
  })

  it('sends only the pending fields, nested, the amount as a number', () => {
    let form = toForm(SAVED)
    form = setPath(form, 'pala.rruga', 'Dëshmorët')
    form = setPath(form, 'shuma', '100')
    form = setPath(form, 'arsyetimi.1', 'P2 i ri')
    expect(patchBody(form, ['pala.rruga', 'shuma', 'arsyetimi.1'], [[50, 50], [100, 100]])).toEqual({
      pala: { rruga: 'Dëshmorët' }, shuma: 100, arsyetimi: [null, 'P2 i ri'],
    })
  })

  it('sends only the paragraphs typed, so two people can edit different paragraphs', () => {
    let form = toForm({ ...SAVED, arsyetimi: ['P1', 'P2', 'P3'] })
    form = setPath(form, 'arsyetimi.0', 'P1 e re')
    form = setPath(form, 'arsyetimi.2', 'P3 e re')
    expect(patchBody(form, ['arsyetimi.0', 'arsyetimi.2'], [])).toEqual({ arsyetimi: ['P1 e re', null, 'P3 e re'] })
  })

  it('checks the amount against the penal article picked in the form, before it is saved', () => {
    // catalog row 55: 163.1.6 (250–850 €) saved; the inspector picks 166.1.1 (150–500 €) and types 150
    const v = { ...SAVED, nr_katalogut: 55, neni_ndeshkues: '163.1.6', intervalet: [[250, 850]],
      nenet: [{ nr: 55, opsionet: [{ neni: '163.1.6', intervalet: [[250, 850]] }, { neni: '166.1.1', intervalet: [[150, 500]] }] }] }
    let form = setPath(toForm(v), 'neni_ndeshkues', '166.1.1')
    form = setPath(form, 'shuma', '150')
    expect(rangesOf(v, form)).toEqual([[150, 500]])
    expect(patchBody(form, ['neni_ndeshkues', 'shuma'], rangesOf(v, form))).toEqual({ neni_ndeshkues: '166.1.1', shuma: 150 })
    expect(rangesOf(v, toForm(v))).toEqual([[250, 850]])
    expect(rangesOf({ intervalet: [[50, 50]] }, { nr_katalogut: 1, neni_ndeshkues: 'x' })).toEqual([[50, 50]])
  })

  it('does not send an amount outside the range (the form explains it)', () => {
    const form = setPath(toForm(SAVED), 'shuma', '75')
    expect(patchBody(form, ['shuma'], [[50, 50], [100, 100]])).toEqual({})
    expect(previewOf(SAVED, form, [[50, 50], [100, 100]]).shuma).toBe('')
  })

  it('keeps what was typed again while a save was on its way', () => {
    const typed = setPath(toForm(SAVED), 'pala.emri', 'Besnik B')
    const merged = reconcile(typed, { ...SAVED, neni_ndeshkues: '165.1.3' }, ['pala.emri'])
    expect(merged.pala.emri).toBe('Besnik B')
    expect(merged.neni_ndeshkues).toBe('165.1.3')
  })

  it('marks a field the system filled until it is edited', () => {
    const form = toForm(SAVED)
    expect(isSuggested(SAVED, form, 'pala.emri')).toBe(true)
    expect(isSuggested(SAVED, form, 'arsyetimi.0')).toBe(true)
    expect(isSuggested(SAVED, setPath(form, 'pala.emri', 'Arben'), 'pala.emri')).toBe(false)
    expect(isSuggested(SAVED, form, 'pala.mbiemri')).toBe(false)
  })
})

describe('the generate button', () => {
  it('names what is missing, in order', () => {
    const t = (key) => ({ 'fineDecision.button.missing.procesverbali': 'Konfirmo procesverbalin',
      'fineDecision.button.missing.masa': 'Zgjidh masën Gjobë', 'fineDecision.button.missing.neni': 'Konfirmo nenin' })[key]
    expect(missingText(t, ['neni', 'procesverbali', 'masa'])).toBe('Konfirmo procesverbalin · Zgjidh masën Gjobë · Konfirmo nenin')
    expect(missingText(t, [])).toBe('')
  })
})

describe('the bugs fixed in STEP 35', () => {
  it('today is the local day, not the UTC one (00:30 in Kosovo is still yesterday in UTC)', () => {
    expect(localDay(new Date(2026, 11, 22, 0, 30))).toBe('2026-12-22')
    expect(localDay(new Date(2026, 0, 5, 23, 59))).toBe('2026-01-05')
  })

  it('the register link only for the roles that can open /evidenca', () => {
    expect(['drejtor', 'admin', 'inspektor'].map(opensRegister)).toEqual([true, true, false])
  })

  it('every translation key the fine decision pages use exists in sq, en and sr', () => {
    const dir = new URL('.', import.meta.url)
    const used = new Set()
    for (const name of readdirSync(dir).filter((f) => f.endsWith('.jsx') || f === 'helpers.js')) {
      const source = readFileSync(new URL(name, dir), 'utf8')
      // t('a.b') and t(`a.b.${x}`) — the dynamic part checked through the known values below
      for (const [, key] of source.matchAll(/\bt\('([a-zA-Z0-9_.]+)'/g)) used.add(key)
    }
    expect(used.size).toBeGreaterThan(40)
    const dynamic = [
      ...['A', 'B', 'C', 'D'].map((s) => `fineDecision.scenarios.${s}`),
      ...['draft', 'leshuar', 'anuluar'].map((s) => `fineDecision.status.${s}`),
      ...['procesverbali', 'masa', 'neni'].map((m) => `fineDecision.button.missing.${m}`),
      ...['detyre_zyrtare', 'informacion_foto', 'urdhrese'].map((s) => `fineDecision.start.${s}`),
      ...['e_re', 'ne_shqyrtim', 'pranuar', 'refuzuar'].map((s) => `fineDecision.appealStatus.${s}`),
      ...['prefiksi', 'llogaria', 'dite_pagese', 'dite_ankese', 'baza_ligjore', 'keshilla_juridike', 'verejtja', 'shperndarja'].map((f) => `fineTemplate.fields.${f}`),
    ]
    for (const language of ['sq', 'en', 'sr']) {
      for (const key of [...used, ...dynamic]) {
        expect(i18n.exists(key, { lng: language, count: 2 }) || i18n.exists(key, { lng: language }), `${language}: ${key}`).toBe(true)
      }
    }
  })
})

describe('the full-screen decision (STEP 37)', () => {
  it('finds the drawer field and section of each value of the document', () => {
    expect(fieldTarget('pala.emri')).toEqual({ input: 'vg-pala.emri', section: 'seksioni-pala' })
    expect(fieldTarget('automjeti.vin')).toEqual({ input: 'vg-automjeti.vin', section: 'seksioni-automjeti' })
    expect(fieldTarget('arsyetimi')).toEqual({ input: 'vg-arsyetimi-0', section: 'seksioni-arsyetimi' })
    expect(fieldTarget('arsyetimi.2')).toEqual({ input: 'vg-arsyetimi-2', section: 'seksioni-arsyetimi' })
    expect(fieldTarget('numri')).toEqual({ input: 'vg-numri_manual', section: 'seksioni-gjoba' })
    // the template's values (the admin's) have no input here: the section, which says where they come from
    expect(fieldTarget('llogaria').section).toBe('seksioni-gjoba')
    expect(fieldTarget('pv_meparshem_data').section).toBe('seksioni-urdhresa')
    expect(fieldTarget('nr_katalogut').section).toBe('seksioni-baza')
  })

  it('names the PDF as the server does', () => {
    expect(pdfName({ id: 7, numri_shfaqur: '13 Nr.45', statusi: 'leshuar' })).toBe('Vendim-gjobe-13-Nr-45.pdf')
    expect(pdfName({ id: 7, numri_shfaqur: '13 Nr. ___', statusi: 'draft' })).toBe('Vendim-gjobe-13-Nr-draft.pdf')
    expect(pdfName({ id: 7, numri_shfaqur: null, statusi: 'anuluar' })).toBe('Vendim-gjobe-7-anuluar.pdf')
  })
})
