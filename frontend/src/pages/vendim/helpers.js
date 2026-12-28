/* The fine decision's editor (STEP 35): the form state, the autosave body, the marks of what the
   system / AI filled. Pure functions (tested in helpers.test.js). */

import { REQUIRED, TEXT_BLOCKS, VEHICLE_SCENARIOS, amountAllowed, ownTexts } from './tekst'

export const AUTOSAVE_DELAY_MS = 900
export const STATUS_TONE = { draft: 'amber', leshuar: 'green', anuluar: 'neutral' }
export const PARTY_FIELDS = ['emri', 'mbiemri', 'nr_personal', 'vendbanimi', 'rruga', 'biznesi', 'forma', 'nrb',
  'adresa_selise', 'seli', 'pergjegjesi', 'urdhresa']
export const VEHICLE_FIELDS = ['lloji', 'marka', 'ngjyra', 'targat', 'vin', 'regjistrim_deri']
const SIMPLE = ['skenari', 'fillimi', 'nr_katalogut', 'neni_ndeshkues', 'mpb_data', 'd_veprimi', 'd_pershkrimi',
  'pv_meparshem_nr', 'pv_meparshem_data', 'foto_bashkangjitur', 'nr_fatures', 'data_vendimit', 'numri_manual']

/** The party fields shown for each scenario (the required ones first, then the optional). */
export const PARTY_BY_SCENARIO = {
  A: ['emri', 'mbiemri', 'nr_personal', 'vendbanimi', 'rruga'],
  B: ['biznesi', 'forma', 'nrb', 'adresa_selise'],
  C: ['emri', 'mbiemri', 'vendbanimi', 'nr_personal'],
  D: ['forma', 'biznesi', 'nrb', 'rruga', 'seli', 'pergjegjesi', 'nr_personal', 'urdhresa'],
}

export const hasVehicle = (scenario) => VEHICLE_SCENARIOS.includes(scenario)
export const isRequired = (scenario, group, field) => (REQUIRED[scenario]?.[group] ?? []).includes(field)

/** The editable fields of a decision, as the form holds them (texts, the amount as a string). */
export function toForm(v) {
  const form = Object.fromEntries(SIMPLE.map((key) => [key, v[key] ?? (key === 'foto_bashkangjitur' || key === 'numri_manual' ? false : '')]))
  form.shuma = v.shuma === null || v.shuma === undefined ? '' : String(v.shuma)
  form.pala = Object.fromEntries(PARTY_FIELDS.map((key) => [key, v.pala?.[key] ?? '']))
  form.automjeti = Object.fromEntries(VEHICLE_FIELDS.map((key) => [key, v.automjeti?.[key] ?? '']))
  form.arsyetimi = [...(v.arsyetimi ?? [])]
  // STEP 39: every fixed paragraph, as the decision words it (its own text, else the template's)
  form.tekste = Object.fromEntries(TEXT_BLOCKS.map((key) => [key, v.tekste?.[key] ?? v.tekste_standarde?.[key] ?? '']))
  return form
}

/** "pala.emri" → form.pala.emri; "arsyetimi.1" → form.arsyetimi[1]. */
export function getPath(form, path) {
  const [head, tail] = path.split('.')
  if (tail === undefined) return form[head]
  return head === 'arsyetimi' ? form.arsyetimi?.[Number(tail)] : form[head]?.[tail]
}

export function setPath(form, path, value) {
  const [head, tail] = path.split('.')
  if (tail === undefined) return { ...form, [head]: value }
  if (head === 'arsyetimi') {
    const list = [...(form.arsyetimi ?? [])]
    list[Number(tail)] = value
    return { ...form, arsyetimi: list }
  }
  return { ...form, [head]: { ...form[head], [tail]: value } }
}

/** The pending changes as the PATCH body: nested party / vehicle fields, the whole reasoning, the amount
    as a number — an amount outside the allowed ranges is not sent (the form shows why). */
export function patchBody(form, paths, ranges, standard = {}) {
  const body = {}
  for (const path of paths) {
    const [head, tail] = path.split('.')
    if (head === 'pala' || head === 'automjeti') body[head] = { ...body[head], [tail]: form[head][tail] }
    // a paragraph typed back to the template's words (or emptied) is the template's again: ''
    else if (head === 'tekste') body.tekste = { ...body.tekste, [tail]: ownTexts({ [tail]: form.tekste[tail] }, standard)[tail] ?? '' }
    else if (head === 'arsyetimi' && tail !== undefined) {
      // only the paragraphs typed here (null = unchanged): a colleague's edit of another paragraph stays
      body.arsyetimi = body.arsyetimi ?? form.arsyetimi.map(() => null)
      body.arsyetimi[Number(tail)] = form.arsyetimi[Number(tail)]
    } else if (head === 'arsyetimi') body.arsyetimi = form.arsyetimi
    else if (head === 'shuma') {
      if (form.shuma === '') body.shuma = null
      else if (amountAllowed(form.shuma, ranges)) body.shuma = Number(form.shuma)
    } else if (head === 'nr_katalogut') body.nr_katalogut = form.nr_katalogut === '' ? null : Number(form.nr_katalogut)
    else body[head] = form[head] === '' ? null : form[head]
  }
  return body
}

/** The amounts the penal article chosen in the form allows, before that choice is saved (the server's ranges
    are those of the article saved last: an amount typed right after picking another article is checked
    against the new one). */
export function rangesOf(v, form) {
  const article = v?.nenet?.find((n) => n.nr === Number(form?.nr_katalogut))
  const penal = article?.opsionet?.find((o) => o.neni === form?.neni_ndeshkues)
  return penal ? penal.intervalet : (v?.intervalet ?? [])
}

/** After a save: the server's values, except the fields typed again meanwhile (still pending). */
export function reconcile(form, saved, pendingPaths) {
  let next = toForm(saved)
  for (const path of pendingPaths) next = setPath(next, path, getPath(form, path))
  return next
}

/** True while a field still holds what the system / AI filled (it is marked until edited). */
export function isSuggested(v, form, path) {
  const suggested = v?.sugjeruar?.[path]
  if (suggested === null || suggested === undefined || suggested === '') return false
  return String(getPath(form, path) ?? '') === String(suggested)
}

/** The decision for the preview: the server's state with the form typed on top. */
export function previewOf(v, form, ranges) {
  return {
    ...v,
    ...form,
    nr_katalogut: form.nr_katalogut === '' ? null : form.nr_katalogut,
    shuma: amountAllowed(form.shuma, ranges) ? Number(form.shuma) : '',
    tekste: ownTexts(form.tekste, v.tekste_standarde),
  }
}

/** The changes of a correction (STEP 39): every field whose value differs from the issued decision's, as the
    PATCH body of the autosave (only those fields are sent). */
export function changedPaths(v, form) {
  const saved = toForm(v)
  const paths = []
  for (const [key, value] of Object.entries(form)) {
    if (key === 'pala' || key === 'automjeti' || key === 'tekste') {
      for (const [field, text] of Object.entries(value)) if (String(text ?? '') !== String(saved[key]?.[field] ?? '')) paths.push(`${key}.${field}`)
    } else if (key === 'arsyetimi') {
      const length = Math.max(value.length, saved.arsyetimi.length)
      if (Array.from({ length }, (_, i) => value[i] ?? '').join('\u0000') !== Array.from({ length }, (_, i) => saved.arsyetimi[i] ?? '').join('\u0000')) paths.push('arsyetimi')
    } else if (String(value ?? '') !== String(saved[key] ?? '')) paths.push(key)
  }
  return paths
}

/** A changed field in words (the version history): "Shuma (€)", "Rruga", "Andaj …" */
export function changedLabel(t, path) {
  if (path === 'arsyetimi') return t('fineDecision.sections.reasoning')
  if (path.startsWith('tekste.')) return t(`fineDecision.texts.${path.slice(7)}`)
  return t(`fineDecision.fields.${path}`)
}

const MISSING_ORDER = ['procesverbali', 'masa', 'neni']

/** The tooltip of a disabled "Gjenero vendim për gjobë": "Konfirmo procesverbalin · Zgjidh masën Gjobë · Konfirmo nenin". */
export function missingText(t, missing) {
  return MISSING_ORDER.filter((m) => missing.includes(m)).map((m) => t(`fineDecision.button.missing.${m}`)).join(' · ')
}

/** The day in the user's time zone as YYYY-MM-DD (toISOString is UTC: just after midnight in Kosovo it
    would still say yesterday, and the date pickers' max would refuse today). */
export function localDay(now = new Date()) {
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
}

/** The case register (where the appeals are handled) is the director's and the admin's page only. */
export function opensRegister(role) {
  return role === 'drejtor' || role === 'admin'
}

/* The drawer section and input of a field of the document ("pala.emri", "arsyetimi.1", "shuma", …). */
const SECTION_OF = [
  [/^pala\./, 'seksioni-pala'],
  [/^(automjeti\.|mpb_data)/, 'seksioni-automjeti'],
  [/^(d_|pv_meparshem)/, 'seksioni-urdhresa'],
  [/^(neni_ndeshkues|shuma|nr_fatures|data_vendimit|numri|dite_pagese|llogaria)$/, 'seksioni-gjoba'],
  [/^nr_katalogut$/, 'seksioni-baza'],
  [/^arsyetimi/, 'seksioni-arsyetimi'],
  [/^(skenari|fillimi)$/, 'seksioni-skenari'],
  [/^tekste\./, 'seksioni-tekstet'],
]
export function fieldTarget(path) {
  const section = SECTION_OF.find(([pattern]) => pattern.test(path))?.[1] ?? null
  if (path === 'arsyetimi') return { input: 'vg-arsyetimi-0', section }
  if (path.startsWith('arsyetimi.')) return { input: `vg-arsyetimi-${path.split('.')[1]}`, section }
  if (path === 'numri') return { input: 'vg-numri_manual', section }
  return { input: `vg-${path}`, section }
}

/** The decision's PDF file name, as the server names it. */
export function pdfName(v) {
  const name = String(v.numri_shfaqur ?? '').replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '') || String(v.id)
  return `Vendim-gjobe-${name}${{ draft: '-draft', anuluar: '-anuluar' }[v.statusi] ?? ''}.pdf`
}
