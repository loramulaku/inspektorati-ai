import { describe, expect, it } from 'vitest'
import { applyFilters, choices, dayOf, hasFilters, readFilters, withFilter, withoutFilters } from './filters'

const ROWS = [
  { id: 1, numri: 'PV-2026-0001', subjekti: 'Kafe Bar Dardania', inspektoret: ['Arta Krasniqi'], kategoria: 'Tregje', status: 'mbyllur', at: '2026-12-20T10:00:00' },
  { id: 2, numri: 'PV-2026-0002', subjekti: 'Çarshia e Vjetër', inspektoret: ['Blerim Gashi', 'Arta Krasniqi'], kategoria: 'Ndriçim publik', status: 'procesverbal', at: '2026-12-24' },
  { id: 3, numri: 'PV-2026-0003', subjekti: null, inspektoret: [], kategoria: null, status: 'procesverbal', at: null },
]
const fields = (r) => ({ texts: [r.numri, r.subjekti], inspectors: r.inspektoret, subcategory: r.kategoria, status: r.status, day: r.at })
const ids = (filters) => applyFilters(ROWS, { ...readFilters(new URLSearchParams()), ...filters }, fields).map((r) => r.id)

describe('the work lists filters (STEP 40)', () => {
  it('no filter: every row', () => {
    expect(ids({})).toEqual([1, 2, 3])
    expect(hasFilters(readFilters(new URLSearchParams('tab=draft')))).toBe(false)
    expect(hasFilters(readFilters(new URLSearchParams('q=bar')))).toBe(true)
  })

  it('the search: every word, Albanian letters and capitals ignored', () => {
    expect(ids({ q: 'carshia' })).toEqual([2])
    expect(ids({ q: 'BAR dardania' })).toEqual([1])
    expect(ids({ q: '0003' })).toEqual([3])
    expect(ids({ q: 'bar vjeter' })).toEqual([])
  })

  it('the inspector (any member of the team), the subcategory, the status', () => {
    expect(ids({ inspektori: 'Arta Krasniqi' })).toEqual([1, 2])
    expect(ids({ inspektori: 'blerim gashi' })).toEqual([2])
    expect(ids({ nenkategoria: 'Tregje' })).toEqual([1])
    expect(ids({ statusi: 'procesverbal' })).toEqual([2, 3])
    expect(applyFilters(ROWS, { statusi: 'paguar' }, (r) => ({ status: r.id === 1 ? ['leshuar', 'paguar'] : ['leshuar'] })).map((r) => r.id)).toEqual([1])
  })

  it('the date range, both ends included; a row without a date leaves once a range is set', () => {
    expect(ids({ nga: '2026-12-21' })).toEqual([2])
    expect(ids({ deri: '2026-12-20' })).toEqual([1])
    expect(ids({ nga: '2026-12-20', deri: '2026-12-24' })).toEqual([1, 2])
    expect(dayOf('2026-12-20T10:00:00')).toBe('2026-12-20')
    expect(dayOf(null)).toBe('')
  })

  it('the filters live in the URL, the tab stays', () => {
    let params = new URLSearchParams('tab=perfunduar')
    params = withFilter(params, 'q', 'bar')
    params = withFilter(params, 'statusi', 'mbyllur')
    expect(params.toString()).toBe('tab=perfunduar&q=bar&statusi=mbyllur')
    expect(withFilter(params, 'q', '').toString()).toBe('tab=perfunduar&statusi=mbyllur')
    expect(withoutFilters(params).toString()).toBe('tab=perfunduar')
  })

  it('the dropdown choices: distinct, sorted the Albanian way', () => {
    expect(choices(ROWS.map((r) => r.inspektoret))).toEqual(['Arta Krasniqi', 'Blerim Gashi'])
    expect(choices(['Zeqiri', 'Çeku', 'Cana', null, 'Cana'])).toEqual(['Cana', 'Çeku', 'Zeqiri'])
  })
})
