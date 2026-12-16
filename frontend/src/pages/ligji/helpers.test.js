import { describe, expect, it } from 'vitest'
import { QUERY_SOURCE, complaintIdFromSearch, formatMatch, penaltyLines, searchError, splitResults } from './helpers'

const result = (nr, extra = {}) => ({
  nr,
  neni: `Neni ${nr}`,
  neni_ndeshkues: 'Neni 160.1',
  gjoba: '100 - 500 €',
  denimi_i_pasigurt: false,
  ngjashmeria: 0.5,
  ...extra,
})

describe('formatMatch', () => {
  it('shows the similarity as a whole percent', () => {
    expect(formatMatch(0.873)).toBe('87%')
    expect(formatMatch(1)).toBe('100%')
    expect(formatMatch(0)).toBe('0%')
  })

  it('shows a dash when there is no value', () => {
    expect(formatMatch(null)).toBe('—')
    expect(formatMatch(undefined)).toBe('—')
  })
})

describe('penaltyLines', () => {
  it('shows a certain penalty as it is', () => {
    expect(penaltyLines(result(1))).toEqual([
      { label: 'Neni ndëshkues', value: 'Neni 160.1' },
      { label: 'Gjoba', value: '100 - 500 €' },
    ])
  })

  it('never shows an uncertain penalty as final', () => {
    const lines = penaltyLines(result(1, { denimi_i_pasigurt: true, gjoba: 'Nuk përcaktohet qartë' }))
    expect(lines.every((line) => line.value.endsWith('(e pasigurt)'))).toBe(true)
  })

  it('shows a dash for an empty penalty', () => {
    expect(penaltyLines(result(1, { neni_ndeshkues: '', gjoba: '' }))[0].value).toBe('—')
  })
})

describe('splitResults', () => {
  const results = [result(5), result(9), result(2)]

  it('puts the best match in the main card by default', () => {
    const { main, others } = splitResults(results, null)
    expect(main.nr).toBe(5)
    expect(others.map((r) => r.nr)).toEqual([9, 2])
  })

  it('puts the clicked result in the main card', () => {
    const { main, others } = splitResults(results, 2)
    expect(main.nr).toBe(2)
    expect(others.map((r) => r.nr)).toEqual([5, 9])
  })

  it('handles no results', () => {
    expect(splitResults([], null)).toEqual({ main: null, others: [] })
  })
})

describe('complaintIdFromSearch', () => {
  it('reads the complaint id from the address', () => {
    expect(complaintIdFromSearch('?kerkesa=12')).toBe(12)
  })

  it('ignores a missing or invalid id', () => {
    expect(complaintIdFromSearch('')).toBeNull()
    expect(complaintIdFromSearch('?kerkesa=abc')).toBeNull()
  })
})

describe('QUERY_SOURCE', () => {
  it('names both possible query sources', () => {
    expect(Object.keys(QUERY_SOURCE)).toEqual(['permbledhja_ai', 'teksti_qytetarit'])
  })
})

describe('searchError', () => {
  it('explains a timeout instead of saying the server is off', () => {
    expect(searchError({ code: 'ETIMEDOUT' })).toMatch(/^Kërkimi po zgjat më shumë se zakonisht/)
  })

  it('keeps the usual messages for every other failure', () => {
    expect(searchError({ code: 'ERR_NETWORK' })).toMatch(/^Serveri nuk përgjigjet/)
    expect(searchError({ response: { status: 404, data: { code: 'kerkesa_not_found' } } })).toBe('Kërkesa nuk u gjet')
  })
})
