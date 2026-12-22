import { api, refreshAccessToken, tokens } from '../api/client'

/* Restoring a session after a page load (STEP 34): with an access token, GET /auth/me (an expired
   token is renewed by the axios interceptor); WITHOUT one (deleted from localStorage, or the tab
   never had it) the refresh cookie is asked for a new one first. One restore at a time for the
   whole app: React StrictMode runs effects twice and several protected routes may ask at once, but
   only one /auth/refresh is sent (and across tabs refreshAccessToken holds a Web Lock). */
let restoring = null

/** The logged-in user (GET /auth/me), restoring the access token through the cookie if needed. */
export function restoreSession() {
  if (!restoring) {
    const ready = tokens.getAccess() ? Promise.resolve() : refreshAccessToken(null)
    restoring = ready
      .then(() => api.get('/auth/me'))
      .then((response) => response.data)
      .finally(() => {
        restoring = null
      })
  }
  return restoring
}
