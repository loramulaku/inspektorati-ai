import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, sessionRefused, setSessionExpiredHandler, tokens } from '../api/client'
import { restoreSession } from './session'
import { AuthContext } from './useAuth'

/**
 * Holds the logged-in staff user and the login / logout actions.
 * Staff accounts are created only by an admin, so there is no register here.
 * status:
 *   'idle'    no access token stored: nothing asked yet. A protected page calls ensureSession()
 *             (the refresh cookie may still hold a session); the citizen pages never do.
 *   'loading' a session is being restored;
 *   'ready'   known: `user` is the user, or null (logged out).
 * welcome: { emri, role } for the greeting shown once on the dashboard right after a login.
 *
 * The access token is in localStorage; the refresh token is an httpOnly cookie
 * the browser handles on its own (see api/client.js).
 */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [status, setStatus] = useState(() => (tokens.getAccess() ? 'loading' : 'idle'))
  const [welcome, setWelcome] = useState(null)
  // STEP 44: the server refused the session (both tokens gone, or the refresh token invalid / expired): the login
  // page says so once ("Seanca juaj përfundoi"); a manual logout says nothing
  const [sessionEnded, setSessionEnded] = useState(false)

  // status is already 'loading' when this runs (set at start, or by ensureSession)
  const restore = useCallback(() => {
    return restoreSession()
      .then((me) => setUser(me))
      .catch((error) => {
        // the server refused the session → forget the access token (the cookie is already cleared);
        // offline / a server error: nothing is cleared, the login page is shown for now
        if (sessionRefused(error)) {
          tokens.clear()
          setSessionEnded(true)
        }
        setUser(null)
      })
      .finally(() => setStatus('ready'))
  }, [])

  useEffect(() => {
    setSessionExpiredHandler(() => {
      setUser(null)
      setSessionEnded(true)
      setStatus('ready')
    })
    // after a page reload with an access token: who is logged in?
    if (tokens.getAccess()) restore()
  }, [restore])

  /** Called by a protected page: restore the session if nobody asked yet. */
  const ensureSession = useCallback(() => {
    if (status !== 'idle') return
    setStatus('loading')
    restore()
  }, [status, restore])

  const login = useCallback(async (email, password) => {
    const { data } = await api.post('/auth/login', { email, password }) // also sets the refresh cookie
    tokens.setAccess(data.access_token)
    setUser(data.user)
    setStatus('ready')
    setSessionEnded(false)
    setWelcome({ emri: data.user.emri, role: data.user.role })
    return data.user
  }, [])

  const logout = useCallback(async () => {
    try {
      await api.post('/auth/logout') // revokes the refresh token and clears the cookie
    } catch {
      // the server is unreachable: logging out locally still ends the session here
    }
    tokens.clear()
    setUser(null)
    setStatus('ready')
    setSessionEnded(false)
    setWelcome(null)
  }, [])

  const dismissWelcome = useCallback(() => setWelcome(null), [])

  const value = useMemo(
    () => ({ user, status, welcome, sessionEnded, login, logout, ensureSession, dismissWelcome }),
    [user, status, welcome, sessionEnded, login, logout, ensureSession, dismissWelcome],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
