import { afterEach, describe, expect, it, vi } from 'vitest'
import { fold, matchesAll, matchRank, searchSender, searchWords, withQuery } from './search'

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

describe('the search box pause (STEP 42)', () => {
  afterEach(() => vi.useRealTimers())

  it('searches once the typing pauses, with the handler of NOW, not of the render the key was typed in', () => {
    vi.useFakeTimers()
    const calls = []
    const sender = searchSender(300, (text) => calls.push(['old tab', text]))
    sender.change('ura')
    sender.change('ura e')
    // a tab clicked during the pause: a new render, a new handler (it knows the new tab)
    sender.update((text) => calls.push(['new tab', text]))
    vi.advanceTimersByTime(299)
    expect(calls).toEqual([])
    vi.advanceTimersByTime(1)
    expect(calls).toEqual([['new tab', 'ura e']]) // once, the last text, the new tab kept
  })

  it('Enter / × send at once and drop the pending search; cancel drops it too', () => {
    vi.useFakeTimers()
    const calls = []
    const sender = searchSender(300, (text) => calls.push(text))
    sender.change('ura')
    sender.send('')
    vi.advanceTimersByTime(1000)
    expect(calls).toEqual([''])
    sender.change('lumi')
    sender.cancel()
    vi.advanceTimersByTime(1000)
    expect(calls).toEqual([''])
  })
})
