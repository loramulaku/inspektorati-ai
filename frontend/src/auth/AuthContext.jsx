import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, setSessionExpiredHandler, tokens } from '../api/client'
import { AuthContext } from './useAuth'

/**
 * Holds the logged-in staff user and the login / logout actions.
 * Staff accounts are created only by an admin, so there is no register here.
 * status: 'loading' while an existing session is being restored, then 'ready'.
 * welcome: { emri, role } for the greeting shown once on the dashboard right after a login.
 *
 * The access token is in localStorage; the refresh token is an httpOnly cookie
 * the browser handles on its own (see api/client.js).
 */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  // A stored access token means there is a session to restore (citizens have none: no call).
  const [status, setStatus] = useState(() => (tokens.getAccess() ? 'loading' : 'ready'))
  const [welcome, setWelcome] = useState(null)

  useEffect(() => {
    setSessionExpiredHandler(() => setUser(null))

    // After a page reload: who is logged in? An expired access token is renewed
    // through the refresh cookie by the axios interceptor.
    if (!tokens.getAccess()) {
      return
    }
    api
      .get('/auth/me')
      .then((response) => setUser(response.data))
      .catch((error) => {
        // Forget the session only if the server rejected it, not when it's offline.
        if (error.response?.status === 401) tokens.clear()
      })
      .finally(() => setStatus('ready'))
  }, [])

  const login = useCallback(async (email, password) => {
    const { data } = await api.post('/auth/login', { email, password }) // also sets the refresh cookie
    tokens.setAccess(data.access_token)
    setUser(data.user)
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
    setWelcome(null)
  }, [])

  const dismissWelcome = useCallback(() => setWelcome(null), [])

  const value = useMemo(
    () => ({ user, status, welcome, login, logout, dismissWelcome }),
    [user, status, welcome, login, logout, dismissWelcome],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
