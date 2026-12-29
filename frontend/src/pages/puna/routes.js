/* The pages of the main flow (STEP 40), one place for their addresses: the sidebar, the breadcrumbs, the
   redirects of the old addresses and the tests use them. */

export const FLOW = {
  inspektor: { kerkesat: '/inspektor/kerkesat', procesverbalet: '/inspektor/procesverbalet', vendimet: '/inspektor/vendimet' },
  drejtor: { kerkesat: '/drejtor/caktimi', procesverbalet: '/drejtor/procesverbalet', vendimet: '/drejtor/vendimet' },
  admin: { vendimet: '/vendimet-gjobe' },
}

/** The address of a flow page for a role (null if the role has none). */
export function flowPath(role, page) {
  return FLOW[role]?.[page] ?? null
}

/** The i18n key of a flow page's name, per role (the director's lists hold only finished work). */
export function flowLabel(role, page) {
  if (page === 'procesverbalet') return role === 'drejtor' ? 'nav.procesverbalsDone' : 'nav.procesverbals'
  if (page === 'vendimet') return { drejtor: 'nav.decisionsDone', admin: 'nav.fineDecisions' }[role] ?? 'nav.decisions'
  return role === 'drejtor' ? 'nav.assignment' : 'nav.myRequests'
}

// the director's old tab of drafts no longer exists: their list holds only confirmed procesverbale
const DROPPED_FOR_DIRECTOR = ['tab']

/** Where an old address goes: its new page with the same search (?q=…), or null (the role has no such page). */
export function legacyTarget(page, role, search = '') {
  if (page === 'anuluara') return role === 'drejtor' ? '/drejtor/caktimi?tab=cancelled' : null
  const path = flowPath(role, page)
  if (!path) return null
  const params = new URLSearchParams(search)
  if (role === 'drejtor') DROPPED_FOR_DIRECTOR.forEach((key) => params.delete(key))
  const rest = params.toString()
  return rest ? `${path}?${rest}` : path
}

/** STEP 42: the address of one decision — the director's read-only view is /drejtor/vendimet/:id (their old
    /vendim-gjobe/:id leads there); the inspector and the admin open /vendim-gjobe/:id. */
export function decisionPath(role, id) {
  return role === 'drejtor' ? `/drejtor/vendimet/${id}` : `/vendim-gjobe/${id}`
}
