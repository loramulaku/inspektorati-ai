import { useCallback } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

/* "← Kthehu" (STEP 27): back to the previous page when the user came from inside the app,
   otherwise (a page opened by a direct link, a new tab) to the page's logical parent. */

/** Is there an earlier page of this app in this tab? React Router numbers its history entries
    (history.state.idx: 0 for the first page of a tab, +1 per in-app navigation, kept on a reload
    and on a replace). Without that number, the first entry's key is "default". */
export function hasInAppHistory(location, state = typeof window === 'undefined' ? null : window.history.state) {
  if (typeof state?.idx === 'number') return state.idx > 0
  return Boolean(location?.key) && location.key !== 'default'
}

/** -1 (go back) or the parent path. */
export function backTarget(location, parent, state) {
  return hasInAppHistory(location, state) ? -1 : parent
}

/** A click handler for the back button. */
export function useBack(parent) {
  const navigate = useNavigate()
  const location = useLocation()
  return useCallback(() => {
    const target = backTarget(location, parent)
    if (target === -1) navigate(-1)
    else navigate(target, { replace: true })
  }, [navigate, location, parent])
}

/** The staff home ("Paneli") of a role. */
export function panelPath(role) {
  return { inspektor: '/inspektor', drejtor: '/drejtor', admin: '/admin' }[role] ?? '/'
}

/** The list a case belongs to: the inspector's requests, the director's assignment page (STEP 40). */
export function caseListPath(role) {
  return role === 'drejtor' ? '/drejtor/caktimi' : '/inspektor/kerkesat'
}

/** The i18n key of that list (for the breadcrumb). */
export function caseListLabel(role) {
  return role === 'drejtor' ? 'nav.assignment' : 'nav.myRequests'
}

/** Breadcrumb of a procesverbal (STEP 40): Paneli › Procesverbalet (the director: "… e përfunduara") › VU-… › PV-…. */
export function procesverbalCrumbs(role, kerkesa, last) {
  const list = role === 'drejtor' ? { key: 'nav.procesverbalsDone', to: '/drejtor/procesverbalet' } : { key: 'nav.procesverbals', to: '/inspektor/procesverbalet' }
  return [
    { key: 'nav.panel', to: panelPath(role) },
    list,
    kerkesa ? { text: kerkesa.numri, to: `/kerkesat/${kerkesa.id}/kategorizim` } : null,
    last,
  ].filter(Boolean)
}

/** Breadcrumb trail of a case page: Paneli › (list) › VU-… [› more]. Labels are i18n keys or text. */
export function caseCrumbs(role, kerkesa, ...rest) {
  return [
    { key: 'nav.panel', to: panelPath(role) },
    { key: caseListLabel(role), to: caseListPath(role) },
    kerkesa ? { text: kerkesa.numri, to: rest.length ? `/kerkesat/${kerkesa.id}/kategorizim` : undefined } : null,
    ...rest,
  ].filter(Boolean)
}
