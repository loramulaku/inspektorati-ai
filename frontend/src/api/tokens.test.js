import { AxiosError } from 'axios'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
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
