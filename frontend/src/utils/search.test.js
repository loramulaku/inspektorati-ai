import { describe, expect, it } from 'vitest'
import { fold, matchesAll, matchRank, searchWords, withQuery } from './search'

describe('search helpers (STEP 39)', () => {
  it('folds the Albanian letters and capitals: ë = e, ç = c', () => {
    expect(fold('Çarshia e Gjatë')).toBe('carshia e gjate')
    expect(fold('  DRITËRO   Çeku ')).toBe('dritero ceku')
    expect(fold(null)).toBe('')
    expect(fold('Šabanović')).toBe('sabanovic') // the Serbian names too
  })

  it('splits the query into at most six words', () => {
    expect(searchWords(' a  b c d e f g ')).toEqual(['a', 'b', 'c', 'd', 'e', 'f'])
    expect(searchWords('x'.repeat(80))[0]).toHaveLength(60)
    expect(searchWords('   ')).toEqual([])
  })

  it('needs every word somewhere in the texts', () => {
    const texts = ['VU-2026-0042', 'Shpëtim Gashi', 'Rruga e Çarshisë 4']
    expect(matchesAll('gashi carshise', texts)).toBe(true)
    expect(matchesAll('vu-2026-0042', texts)).toBe(true)
    expect(matchesAll('gashi prizren', texts)).toBe(false)
    expect(matchesAll('', texts)).toBe(true)
  })

  it('ranks a place: the start of the name first, then a word, then elsewhere', () => {
    expect(matchRank('sar', 'Sarajet')).toBe(0)
    expect(matchRank('gjat', 'Çarshia e Gjatë')).toBe(1)
    expect(matchRank('rsh', 'Çarshia e Gjatë')).toBe(2)
    expect(matchRank('prizren', 'Ferizaj')).toBe(null)
    expect(matchRank('', 'Ferizaj')).toBe(null)
  })

  it('keeps the other URL params when q changes', () => {
    const params = new URLSearchParams('tab=requests&q=old')
    expect(withQuery(params, ' gashi ').toString()).toBe('tab=requests&q=gashi')
    expect(withQuery(params, '').toString()).toBe('tab=requests')
    expect(params.toString()).toBe('tab=requests&q=old') // not changed in place
  })
})
