import { Navigate, useLocation, useParams } from 'react-router-dom'
import { useAuth } from '../../auth/useAuth'
import { panelPath } from '../../nav/back'
import VendimetGjobe from '../vendim/VendimetGjobe'
import { legacyTarget } from './routes'

/* STEP 40: the old addresses of the flow lead to the new pages (a bookmark, a link in a notification, an old
   tab): /inspektor/rastet, /procesverbalet, /vendimet-gjobe, /drejtor/anuluara. The search and the filters
   come along. The admin keeps "Vendimet për gjobë" (/vendimet-gjobe), the decisions read-only. */

export function LegacyRedirect({ page }) {
  const { user } = useAuth()
  const location = useLocation()
  const target = legacyTarget(page, user?.role, location.search)
  return <Navigate to={target ?? panelPath(user?.role)} replace />
}

export function DecisionsForRole() {
  const { user } = useAuth()
  if (user?.role === 'admin') return <VendimetGjobe />
  return <LegacyRedirect page="vendimet" />
}

/** STEP 43: STEP 42 gave the director's decision its own address, /drejtor/vendimet/:id; the decision is again one
    page for everyone, /vendim-gjobe/:id (read-only for the director: the server gives them no action), and a link
    to the old address still opens it. */
export function DirectorDecisionRedirect() {
  const { id } = useParams()
  const location = useLocation()
  return <Navigate to={`/vendim-gjobe/${id}${location.search}${location.hash}`} replace />
}
