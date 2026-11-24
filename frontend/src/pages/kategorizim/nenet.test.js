import { describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import { confirmedNumbers, panelArticles, selectionChanged } from './nenet'

const DATA = {
  rezultatet: [
    { nr: 120, neni: 'Neni 64', shkelja: 'Moskujdesi për ndriçimin', ngjashmeria: 0.71, perputhje_e_dobet: false },
    { nr: 241, neni: 'Neni 10', shkelja: 'Hedhja e mbeturinave', ngjashmeria: 0.31, perputhje_e_dobet: true },
  ],
  konfirmuara: [
    { nr_katalogut: 120, neni: 'Neni 64', shkelja: 'Moskujdesi për ndriçimin' },
    { nr_katalogut: 7, neni: 'Neni 3', shkelja: 'Tjetër' },
  ],
}

describe('the "Nenet përkatëse" panel', () => {
  it('starts with the confirmed articles ticked', () => {
    expect(confirmedNumbers(DATA)).toEqual([120, 7])
    expect(confirmedNumbers(null)).toEqual([])
  })

  it('lists the suggestions, then a confirmed article the search no longer returns', () => {
    const list = panelArticles(DATA)
    expect(list.map((a) => a.nr)).toEqual([120, 241, 7])
    expect(list[2]).toMatchObject({ nr: 7, neni: 'Neni 3', confirmedOnly: true })
    expect(panelArticles({ rezultatet: [], konfirmuara: [] })).toEqual([])
  })

  it('enables "Konfirmo" only when the selection changed', () => {
    expect(selectionChanged([7, 120], DATA)).toBe(false) // same set, any order
    expect(selectionChanged([120], DATA)).toBe(true)
    expect(selectionChanged([120, 7, 241], DATA)).toBe(true)
  })

  it('every text of the panel exists in all three languages', () => {
    const keys = ['button', 'title', 'why', 'select', 'confirmed', 'notSuggestedNow', 'confirmedList', 'noneConfirmed',
      'confirmedBy', 'confirm', 'saved', 'locked', 'readOnly'].map((k) => `articles.${k}`)
    keys.push('procesverbal.viewPdf', 'procesverbal.print', 'procesverbal.pdfTitle', 'procesverbal.confirmedArticles',
      'procesverbal.articlesOnRequest', 'procesverbal.noConfirmedArticles', 'procesverbal.articlesHint',
      'errors.nen_not_found', 'errors.nenet_not_in_team', 'errors.nenet_locked', 'errors.nenet_case_closed')
    for (const key of keys) for (const lng of ['sq', 'en', 'sr']) expect(i18n.exists(key, { lng }), `${lng}: ${key}`).toBe(true)
    expect(i18n.getFixedT('sq')('articles.button')).toBe('Nenet përkatëse')
  })
})
