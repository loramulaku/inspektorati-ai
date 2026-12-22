import { AxiosError } from 'axios'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { restoreSession } from '../auth/session'
import { ACCESS_KEY, api, authApi, refreshAccessToken, setSessionExpiredHandler, tokens } from './client'

/* The STEP 21 token flow, with fake axios adapters (no network):
   access token in localStorage, refresh only through the cookie (/auth/refresh),
   one refresh for many concurrent 401s, the request retried, logout on failure. */

function fakeStorage() {
  const data = new Map()
  return {
    getItem: (k) => (data.has(k) ? data.get(k) : null),
    setItem: (k, v) => data.set(k, String(v)),
    removeItem: (k) => data.delete(k),
    keys: () => [...data.keys()],
  }
}

function reply(config, status, data) {
  const response = { data, status, statusText: String(status), headers: {}, config }
  if (status >= 400) throw new AxiosError(`HTTP ${status}`, 'ERR_BAD_REQUEST', config, null, response)
  return response
}

let storage
let apiCalls
let refreshCalls

/** The API accepts only `valid` as the access token; /auth/refresh answers with `next`. */
function backend({ valid, next = 'new-token', refreshFails = false }) {
  api.defaults.adapter = async (config) => {
    apiCalls.push({ url: config.url, token: config.headers.Authorization, withCredentials: config.withCredentials })
    return config.headers.Authorization === `Bearer ${valid}` ? reply(config, 200, { ok: config.url }) : reply(config, 401, {})
  }
  authApi.defaults.adapter = async (config) => {
    refreshCalls.push({ url: config.url, withCredentials: config.withCredentials, data: config.data })
    await new Promise((resolve) => setTimeout(resolve, 10)) // concurrent 401s arrive meanwhile
    return refreshFails ? reply(config, 401, { code: 'session_expired' }) : reply(config, 200, { access_token: next })
  }
}

beforeEach(() => {
  storage = fakeStorage()
  vi.stubGlobal('window', { localStorage: storage })
  tokens.clear()
  apiCalls = []
  refreshCalls = []
  setSessionExpiredHandler(() => {})
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('token storage', () => {
  it('keeps only the access token in localStorage', () => {
    tokens.setAccess('abc')
    expect(storage.keys()).toEqual([ACCESS_KEY])
    expect(tokens.getAccess()).toBe('abc')
    tokens.clear()
    expect(storage.keys()).toEqual([])
  })

  it('removes a refresh token left by an older version', () => {
    storage.setItem('inspektorati.refreshToken', 'old-refresh')
    tokens.clear()
    expect(storage.getItem('inspektorati.refreshToken')).toBeNull()
  })

  it('sends the access token as a Bearer header, with credentials (the cookie)', async () => {
    backend({ valid: 'abc' })
    tokens.setAccess('abc')
    await api.get('/auth/me')
    expect(apiCalls).toEqual([{ url: '/auth/me', token: 'Bearer abc', withCredentials: true }])
  })
})

describe('auto-refresh on 401', () => {
  it('an expired access token triggers one refresh and the request is retried', async () => {
    backend({ valid: 'new-token' })
    tokens.setAccess('expired')
    const response = await api.get('/kerkesa/te-miat')
    expect(response.data).toEqual({ ok: '/kerkesa/te-miat' })
    expect(refreshCalls).toHaveLength(1)
    expect(refreshCalls[0]).toMatchObject({ url: '/auth/refresh', withCredentials: true })
    expect(refreshCalls[0].data).toBeUndefined() // no token in the body: only the cookie
    expect(apiCalls.map((c) => c.token)).toEqual(['Bearer expired', 'Bearer new-token'])
    expect(storage.getItem(ACCESS_KEY)).toBe('new-token')
    expect(storage.keys()).toEqual([ACCESS_KEY]) // the refresh token never reaches JS
  })

  it('concurrent expired requests share ONE refresh, and all are retried', async () => {
    backend({ valid: 'new-token' })
    tokens.setAccess('expired')
    const results = await Promise.all(['/a', '/b', '/c'].map((url) => api.get(url)))
    expect(results.map((r) => r.data.ok)).toEqual(['/a', '/b', '/c'])
    expect(refreshCalls).toHaveLength(1)
    expect(apiCalls.filter((c) => c.token === 'Bearer new-token')).toHaveLength(3)
  })

  it('a token already renewed by another tab is used without a refresh', async () => {
    backend({ valid: 'from-other-tab' })
    tokens.setAccess('expired')
    api.defaults.adapter = (orig => async (config) => {
      const result = orig(config)
      storage.setItem(ACCESS_KEY, 'from-other-tab') // the other tab wrote while this request was out
      return result
    })(api.defaults.adapter)
    const response = await api.get('/a')
    expect(response.status).toBe(200)
    expect(refreshCalls).toHaveLength(0)
  })

  it('a failed refresh clears localStorage and ends the session', async () => {
    backend({ valid: 'never', refreshFails: true })
    const expired = vi.fn()
    setSessionExpiredHandler(expired)
    tokens.setAccess('expired')
    await expect(api.get('/a')).rejects.toMatchObject({ response: { status: 401 } })
    expect(refreshCalls).toHaveLength(1)
    expect(storage.getItem(ACCESS_KEY)).toBeNull()
    expect(expired).toHaveBeenCalledTimes(1)
  })

  it.each(['/auth/login', '/auth/refresh', '/auth/logout'])('%s never triggers a refresh', async (url) => {
    backend({ valid: 'never' })
    await expect(api.post(url)).rejects.toMatchObject({ response: { status: 401 } })
    expect(refreshCalls).toHaveLength(0)
  })

  it('a request is retried only once', async () => {
    backend({ valid: 'something-else', next: 'still-wrong' })
    tokens.setAccess('expired')
    await expect(api.get('/a')).rejects.toMatchObject({ response: { status: 401 } })
    expect(apiCalls).toHaveLength(2)
    expect(refreshCalls).toHaveLength(1)
  })

  it('tabs refresh one at a time: a tab that waited for the lock uses the token the other tab got', async () => {
    backend({ valid: 'from-other-tab' })
    tokens.setAccess('expired')
    const requested = []
    vi.stubGlobal('navigator', {
      locks: {
        request: async (name, task) => {
          requested.push(name)
          storage.setItem(ACCESS_KEY, 'from-other-tab') // the other tab refreshed while this one waited
          return task()
        },
      },
    })
    const response = await api.get('/a')
    expect(response.status).toBe(200)
    expect(requested).toEqual(['inspektorati.refresh'])
    expect(refreshCalls).toHaveLength(0) // the already rotated cookie is never sent again
    expect(apiCalls.map((c) => c.token)).toEqual(['Bearer expired', 'Bearer from-other-tab'])
  })

  it('the refresh runs inside the cross-tab lock when the browser has one', async () => {
    backend({ valid: 'new-token' })
    tokens.setAccess('expired')
    let held = false
    vi.stubGlobal('navigator', {
      locks: {
        request: async (name, task) => {
          held = true
          try {
            return await task()
          } finally {
            held = false
          }
        },
      },
    })
    const original = authApi.defaults.adapter
    let heldDuringRefresh = null
    authApi.defaults.adapter = async (config) => {
      heldDuringRefresh = held
      return original(config)
    }
    await api.get('/a')
    expect(heldDuringRefresh).toBe(true)
    expect(refreshCalls).toHaveLength(1)
  })

  it('refreshAccessToken stores the new access token', async () => {
    backend({ valid: 'x', next: 'fresh' })
    expect(await refreshAccessToken()).toBe('fresh')
    expect(tokens.getAccess()).toBe('fresh')
  })
})

/* STEP 34: a missing access token (deleted, or expired and removed) is renewed through the cookie;
   only the server's refusal ends the session; one refresh however many ask for it. */
describe('a missing access token', () => {
  it('a deleted key is not replaced by the in-memory copy: the request renews it through the cookie', async () => {
    backend({ valid: 'new-token' })
    tokens.setAccess('old-but-valid')
    storage.removeItem(ACCESS_KEY) // deleted in the browser's dev tools
    expect(tokens.getAccess()).toBeNull()
    const response = await api.get('/a')
    expect(response.status).toBe(200)
    expect(apiCalls.map((c) => c.token)).toEqual([undefined, 'Bearer new-token'])
    expect(refreshCalls).toHaveLength(1)
    expect(storage.getItem(ACCESS_KEY)).toBe('new-token') // stored again
  })

  it('the in-memory copy is still used when localStorage cannot be written', async () => {
    backend({ valid: 'kept' })
    storage.setItem = () => {
      throw new Error('QuotaExceededError')
    }
    tokens.setAccess('kept')
    expect(tokens.getAccess()).toBe('kept')
    expect((await api.get('/a')).status).toBe(200)
    expect(refreshCalls).toHaveLength(0)
  })

  it('restoreSession without a token: ONE refresh, then /auth/me — however many times it is asked', async () => {
    backend({ valid: 'new-token' })
    const [first, second] = await Promise.all([restoreSession(), restoreSession()]) // StrictMode's double effect
    expect(first).toEqual({ ok: '/auth/me' })
    expect(second).toBe(first)
    expect(refreshCalls).toHaveLength(1)
    expect(apiCalls).toEqual([expect.objectContaining({ url: '/auth/me', token: 'Bearer new-token' })])
    expect(storage.getItem(ACCESS_KEY)).toBe('new-token')
  })

  it('restoreSession with a token asks /auth/me only', async () => {
    backend({ valid: 'stored' })
    tokens.setAccess('stored')
    await restoreSession()
    expect(refreshCalls).toHaveLength(0)
    expect(apiCalls.map((c) => c.url)).toEqual(['/auth/me'])
  })

  it('restoreSession: a refused cookie rejects with the 401 and sends nothing else', async () => {
    backend({ valid: 'never', refreshFails: true })
    await expect(restoreSession()).rejects.toMatchObject({ response: { status: 401 } })
    expect(apiCalls).toHaveLength(0)
  })

  // also a bug found here: without Web Locks the lock helper returned the stored token as a plain
  // value and `.finally` threw (TypeError) instead of using it
  it('a request whose token is older than the stored one is retried with it: no refresh (the socket case)', async () => {
    backend({ valid: 'renewed' })
    tokens.setAccess('renewed') // the page already refreshed
    expect(await refreshAccessToken('the-socket-token')).toBe('renewed')
    expect(refreshCalls).toHaveLength(0)
  })

  it.each([
    ['offline', () => new AxiosError('Network Error', 'ERR_NETWORK')],
    ['a server error', (config) => new AxiosError('HTTP 500', 'ERR_BAD_RESPONSE', config, null,
      { status: 500, data: {}, headers: {}, config, statusText: '500' })],
  ])('%s during the refresh does not end the session', async (_, failure) => {
    backend({ valid: 'never' })
    authApi.defaults.adapter = async (config) => {
      refreshCalls.push({ url: config.url })
      throw failure(config)
    }
    const expired = vi.fn()
    setSessionExpiredHandler(expired)
    tokens.setAccess('expired')
    await expect(api.get('/a')).rejects.toMatchObject({ response: { status: 401 } })
    expect(refreshCalls).toHaveLength(1)
    expect(expired).not.toHaveBeenCalled()
    expect(storage.getItem(ACCESS_KEY)).toBe('expired') // nothing cleared
  })

  it('only a 401 from /auth/refresh ends the session, and never through /auth/logout', async () => {
    backend({ valid: 'never', refreshFails: true })
    const expired = vi.fn()
    setSessionExpiredHandler(expired)
    tokens.setAccess('expired')
    await expect(api.get('/a')).rejects.toBeTruthy()
    expect(expired).toHaveBeenCalledTimes(1)
    expect(apiCalls.map((c) => c.url)).toEqual(['/a']) // no /auth/logout
    expect(refreshCalls.map((c) => c.url)).toEqual(['/auth/refresh'])
  })
})
