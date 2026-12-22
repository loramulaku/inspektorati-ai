import { describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import { DATA_TIMEOUT, MAP_TIMEOUT, PROBLEMS, firstProblem, needsReload, requestProblem, webglSupported } from './problem'

/* The map's load problems (the endless "Duke u ngarkuar…" on /harta): every failure is named, so
   the page says what happened and offers "Provo përsëri" instead of spinning forever. */

describe('requestProblem', () => {
  it('names a backend that does not have the map route at all (it runs older code)', () => {
    // FastAPI's own 404 for an unknown route: {"detail": "Not Found"}, no code of the app
    expect(requestProblem({ response: { status: 404, data: { detail: 'Not Found' } } })).toBe('outdated')
  })

  it('does not take the app’s own 404 (a case that is not there) for an outdated backend', () => {
    expect(requestProblem({ response: { status: 404, data: { detail: 'Kërkesa nuk u gjet', code: 'not_found' } } })).toBe('load')
  })

  it('names a timeout, a server that does not answer and a server error', () => {
    expect(requestProblem({ code: 'ETIMEDOUT' })).toBe('timeout')
    expect(requestProblem({ code: 'ECONNABORTED' })).toBe('timeout')
    expect(requestProblem({ code: 'ERR_NETWORK', message: 'Network Error' })).toBe('offline')
    expect(requestProblem({ response: { status: 500, data: {} } })).toBe('load')
    expect(requestProblem(undefined)).toBe('offline')
  })
})

describe('firstProblem', () => {
  it('ignores the map’s normal states and takes the first problem', () => {
    expect(firstProblem(null, null, 'loading')).toBeNull()
    expect(firstProblem(null, null, 'ready')).toBeNull()
    expect(firstProblem(null, 'offline', 'timeout')).toBe('offline')
    expect(firstProblem(null, null, 'webgl')).toBe('webgl')
  })
})

describe('webglSupported', () => {
  const documentWith = (contexts) => ({
    createElement: () => ({ getContext: (kind) => contexts[kind] ?? null }),
  })

  it('is false when the browser gives no WebGL context', () => {
    expect(webglSupported(documentWith({}))).toBe(false)
    expect(webglSupported({ createElement: () => { throw new Error('no canvas') } })).toBe(false)
  })

  it('is true with WebGL 2 or 1, and gives the test context back at once', () => {
    let released = 0
    const context = { getExtension: () => ({ loseContext: () => { released += 1 } }) }
    expect(webglSupported(documentWith({ webgl2: context }))).toBe(true)
    expect(webglSupported(documentWith({ webgl: context }))).toBe(true)
    expect(released).toBe(2)
  })
})

describe('the texts', () => {
  it('say every problem, and "Provo përsëri", in Albanian, English and Serbian', () => {
    for (const lang of ['sq', 'en', 'sr']) {
      const t = i18n.getFixedT(lang)
      for (const problem of [...PROBLEMS, 'title', 'retry', 'list']) {
        const key = `map.problem.${problem}`
        expect(t(key), `${lang} ${key}`).not.toBe(key)
      }
      expect(t('map.unlocated.loadError')).not.toBe('map.unlocated.loadError')
      expect(t('common.partLoadError')).not.toBe('common.partLoadError')
    }
    expect(i18n.getFixedT('sq')('map.problem.retry')).toBe('Provo përsëri')
    // the old advice ("Rifreskoni faqen") could never fix a backend without the map
    expect(i18n.getFixedT('sq')('map.problem.outdated')).toMatch(/Riniseni serverin/)
  })

  it('give up on a request before the map itself does', () => {
    expect(DATA_TIMEOUT).toBeLessThan(MAP_TIMEOUT)
  })
})

describe('needsReload', () => {
  it('reloads the page only for a map that timed out (MapLibre’s worker pool lives with the page)', () => {
    expect(needsReload('timeout')).toBe(true)
    for (const problem of ['outdated', 'offline', 'load', 'tiles', 'webgl', 'loading', 'ready', null]) {
      expect(needsReload(problem)).toBe(false)
    }
  })
})
