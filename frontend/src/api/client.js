import axios from 'axios'
import i18n from '../i18n'

// Backend address. Override with VITE_API_URL in frontend/.env if needed.
export const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

/* Token flow (the same for every role):
   - ACCESS token (15 min): kept in localStorage, sent as "Authorization: Bearer".
   - REFRESH token (7 days): an httpOnly cookie set by the backend (Path=/auth).
     JavaScript never sees it; the browser sends it to /auth/refresh and
     /auth/logout because the requests use withCredentials.
   - A 401 from an expired access token triggers ONE refresh (shared by every
     request that failed at the same time); each of them is then retried. Tabs
     refresh one at a time (a Web Lock), because the backend rejects a refresh
     token that was already rotated. If the
     refresh fails, the session is over: localStorage is cleared and the app
     goes back to the login page. */

export const ACCESS_KEY = 'inspektorati.accessToken'
const LEGACY_REFRESH_KEY = 'inspektorati.refreshToken' // before STEP 21 the refresh token was stored here

function storage() {
  try {
    return window.localStorage
  } catch {
    return null // storage blocked: the session lasts until the tab is closed
  }
}

let memoryToken = null // fallback when localStorage is blocked

export const tokens = {
  getAccess() {
    return storage()?.getItem(ACCESS_KEY) ?? memoryToken
  },
  setAccess(token) {
    memoryToken = token
    try {
      storage()?.setItem(ACCESS_KEY, token)
    } catch {
      // storage full / blocked: the in-memory copy is used
    }
  },
  clear() {
    memoryToken = null
    try {
      storage()?.removeItem(ACCESS_KEY)
      storage()?.removeItem(LEGACY_REFRESH_KEY)
    } catch {
      // nothing to clear
    }
  },
}

// A refresh token left in localStorage by an older version is removed: it must never be readable by JS.
try {
  storage()?.removeItem(LEGACY_REFRESH_KEY)
} catch {
  // storage blocked
}

let onSessionExpired = () => {}

/** Called when the session cannot be renewed (the refresh cookie is missing, expired or revoked). */
export function setSessionExpiredHandler(handler) {
  onSessionExpired = handler
}

// withCredentials: the browser sends / stores the httpOnly refresh cookie on cross-origin calls.
// clarifyTimeoutError: a request over its `timeout` fails with code ETIMEDOUT, not the ECONNABORTED of any abort.
export const api = axios.create({
  baseURL: API_URL,
  withCredentials: true,
  transitional: { ...axios.defaults.transitional, clarifyTimeoutError: true },
})
// Only for /auth/refresh, so a failing refresh never goes through the 401 interceptor again.
export const authApi = axios.create({ baseURL: API_URL, withCredentials: true })

api.interceptors.request.use((config) => {
  const token = tokens.getAccess()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Several requests can fail with 401 at the same time; they share one refresh.
let refreshPromise = null
const REFRESH_LOCK = 'inspektorati.refresh'

/** Run `task` while holding a lock shared by every tab of the app (Web Locks API). */
function withTabLock(task) {
  const locks = typeof navigator !== 'undefined' ? navigator.locks : undefined
  return locks ? locks.request(REFRESH_LOCK, task) : task()
}

/** A new access token from the refresh cookie (one call, however many requests are waiting).
    `failedToken` is the access token that got the 401: if, once this tab holds the lock,
    another tab has already stored a different one, that one is used and no refresh is sent
    (the cookie was already rotated by the other tab). */
export function refreshAccessToken(failedToken = tokens.getAccess()) {
  if (!refreshPromise) {
    refreshPromise = withTabLock(() => {
      const stored = tokens.getAccess()
      if (stored && stored !== failedToken) {
        return stored
      }
      return authApi.post('/auth/refresh').then((response) => {
        tokens.setAccess(response.data.access_token)
        return response.data.access_token
      })
    }).finally(() => {
      refreshPromise = null
    })
  }
  return refreshPromise
}

const NO_RETRY = ['/auth/login', '/auth/refresh', '/auth/logout']

function sentToken(config) {
  const header = config.headers?.Authorization ?? config.headers?.authorization
  return typeof header === 'string' ? header.replace(/^Bearer /, '') : null
}

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config
    const canRetry = error.response?.status === 401 && original && !original._retried && !NO_RETRY.includes(original.url)
    if (!canRetry) {
      return Promise.reject(error)
    }
    original._retried = true

    // Another tab (or an earlier request) already renewed the token: just retry with it.
    const stored = tokens.getAccess()
    if (stored && stored !== sentToken(original)) {
      original.headers.Authorization = `Bearer ${stored}`
      return api(original)
    }

    try {
      const token = await refreshAccessToken(sentToken(original))
      original.headers.Authorization = `Bearer ${token}`
      return api(original)
    } catch {
      tokens.clear()
      onSessionExpired() // the AuthProvider forgets the user → ProtectedRoute shows the login page
      return Promise.reject(error)
    }
  },
)

/** Turn an API error into a short message in the chosen language.
    The backend sends {detail: <Albanian>, code}; the code is translated
    (locales: errors.<code>), the Albanian detail is the fallback. */
export function errorMessage(error, fallback) {
  if (!error.response) {
    return i18n.t('errors.network')
  }
  const { detail, code } = error.response.data ?? {}
  if (code && i18n.exists(`errors.${code}`)) {
    return i18n.t(`errors.${code}`)
  }
  if (typeof detail === 'string') {
    return detail
  }
  if (Array.isArray(detail) && detail.length > 0) {
    // FastAPI validation errors [{ loc, msg }]: their texts are Albanian (or English from pydantic)
    if (i18n.resolvedLanguage !== 'sq') return i18n.t('errors.validation')
    return detail.map((item) => item.msg.replace(/^Value error, /, '')).join(' · ')
  }
  return fallback ?? i18n.t('errors.generic')
}
