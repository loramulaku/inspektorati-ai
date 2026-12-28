/* The inspector's work flow (STEP 40), pure so Vitest covers it:
   Kërkesat e mia → "Gjej nenin" → "Krijo procesverbal" → Procesverbalet → "Krijo vendim" → Vendimet. */

/** The articles to confirm and to take back, from the confirmed ones and the ticked ones. */
export function articleChanges(confirmed, picked) {
  const before = new Set(confirmed)
  const after = new Set(picked)
  return {
    add: [...after].filter((nr) => !before.has(nr)).sort((a, b) => a - b),
    remove: [...before].filter((nr) => !after.has(nr)).sort((a, b) => a - b),
  }
}

/** The short "why" of a proposed article: the same subcategory as the request, who it applies to, the fine,
    and how close the match is (a weak one is to be verified). */
export function articleReasons(t, row, search) {
  const reasons = []
  if (row.confirmedOnly) return [t('work.articles.confirmedEarlier')]
  if (row.nenkategoria && search?.nenkategoria && row.nenkategoria === search.nenkategoria) reasons.push(t('work.articles.sameSubcategory'))
  if (row.subjekti) reasons.push(t('work.articles.subject', { subject: row.subjekti }))
  if (row.gjoba) reasons.push(row.denimi_i_pasigurt ? t('work.articles.fineUncertain', { fine: row.gjoba }) : t('work.articles.fine', { fine: row.gjoba }))
  reasons.push(row.perputhje_e_dobet ? t('work.articles.weakHint') : t('work.articles.strong'))
  return reasons
}

/** The procesverbal button of a request in "Kërkesat e mia": 'create' (an assigned request without one),
    'continue' (its draft), 'open' (confirmed), or null (nothing to do here: not assigned, or a cancellation
    request waits for the director). */
export function procesverbalStep(item) {
  if (item.procesverbal_id) return item.procesverbal_status === 'perfunduar' ? 'open' : 'continue'
  return item.status === 'caktuar' && !item.anulim_kerkuar ? 'create' : null
}

/** "Gjej nenin" is offered while the articles can still change: an assigned request without a confirmed
    procesverbal and no cancellation request waiting. */
export function canFindArticles(item) {
  return item.status === 'caktuar' && item.procesverbal_status !== 'perfunduar' && !item.anulim_kerkuar
}

/** The next step of the request, for its badge: 'articles' → 'procesverbal' → 'confirm' → 'decision' → 'done'. */
export function nextStep(item) {
  if (!item.procesverbal_id) return item.nenet_numri > 0 ? 'procesverbal' : 'articles'
  if (item.procesverbal_status !== 'perfunduar') return 'confirm'
  const fine = item.vendim_gjobe
  if (fine && !fine.vendim_id && !(fine.mungon ?? []).includes('masa')) return 'decision'
  return 'done'
}

/** The procesverbal list's decision action: 'create' ("Krijo vendim": confirmed, the measure Gjobë and an
    article), 'open' (the decision exists), 'blocked' (a fine without an article), 'inProgress' (the director:
    a draft decision exists but only its inspectors see it), or null (no fine). */
export function decisionStep(row) {
  const state = row.vendim_gjobe
  if (!state || row.status !== 'perfunduar') return null
  if (state.vendim_id) return 'open'
  if (state.statusi === 'draft') return 'inProgress'
  const missing = state.mungon ?? []
  if (missing.includes('masa')) return null
  return missing.length ? 'blocked' : 'create'
}

/** The statuses a decision counts as for the filters: its own, plus "paguar" once paid. */
export function decisionStatuses(row) {
  return row.paguar_data ? [row.statusi, 'paguar'] : [row.statusi]
}
