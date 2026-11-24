/* Pure helpers of the "Nenet përkatëse" panel (tested with Vitest). */

/** The catalog numbers already confirmed on the request (the panel starts with them ticked). */
export function confirmedNumbers(data) {
  return (data?.konfirmuara ?? []).map((n) => n.nr_katalogut)
}

/** The panel's list: the suggested articles, then any confirmed one the search no longer returns. */
export function panelArticles(data) {
  const suggested = data?.rezultatet ?? []
  const shown = new Set(suggested.map((r) => r.nr))
  const extra = (data?.konfirmuara ?? [])
    .filter((n) => !shown.has(n.nr_katalogut))
    .map((n) => ({ nr: n.nr_katalogut, neni: n.neni, shkelja: n.shkelja, confirmedOnly: true }))
  return [...suggested, ...extra]
}

/** True when the ticked selection differs from what is confirmed (the "Konfirmo" button is enabled). */
export function selectionChanged(selected, data) {
  const before = [...confirmedNumbers(data)].sort((a, b) => a - b)
  const after = [...selected].sort((a, b) => a - b)
  return JSON.stringify(before) !== JSON.stringify(after)
}
