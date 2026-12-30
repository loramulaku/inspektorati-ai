import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, Outlet } from 'react-router-dom'
import { ROLE_HOME } from './roles'
import { useAuth } from './useAuth'

/**
 * Lets the page through only for logged-in users whose role is in `roles`.
 * Not logged in → login page. Wrong role → that user's own dashboard.
 * No access token stored (status 'idle'): the session is first restored through the refresh
 * cookie, on the same URL (STEP 34); only when the server refuses it does the login page show.
 */
export default function ProtectedRoute({ roles }) {
  const { t } = useTranslation()
  const { user, status, sessionEnded, ensureSession } = useAuth()

  useEffect(() => {
    if (status === 'idle') ensureSession()
  }, [status, ensureSession])

  if (status !== 'ready') {
    return (
      <div className="flex min-h-screen items-center justify-center text-meta text-ink-2">
        {t('common.loading')}
      </div>
    )
  }
  if (!user) {
    return <Navigate to="/kycu" replace state={sessionEnded ? { sessionEnded: true } : undefined} />
  }
  if (roles && !roles.includes(user.role)) {
    return <Navigate to={ROLE_HOME[user.role]} replace />
  }
  return <Outlet />
}
