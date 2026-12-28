/* The fine decision "Vendim për ndëshkim me gjobë" (STEP 35) as data: the blocks of the official
   layout in their exact order, built from the decision and the template. The editor's live preview and
   the printed copy render the same blocks (VendimDokument.jsx). The document is ALWAYS Albanian,
   whatever the interface language. The words and the required fields repeat the server's
   (backend/app/services/vendim_gjobe_tekst.py) for the live preview; both are tested on the same examples. */

export const SCENARIOS = ['A', 'B', 'C', 'D']
export const VEHICLE_SCENARIOS = ['B', 'C']
export const MISSING = '________'

const UNITS = ['', 'një', 'dy', 'tre', 'katër', 'pesë', 'gjashtë', 'shtatë', 'tetë', 'nëntë']
const TEENS = ['dhjetë', 'njëmbëdhjetë', 'dymbëdhjetë', 'trembëdhjetë', 'katërmbëdhjetë', 'pesëmbëdhjetë',
  'gjashtëmbëdhjetë', 'shtatëmbëdhjetë', 'tetëmbëdhjetë', 'nëntëmbëdhjetë']
const TENS = ['', '', 'njëzet', 'tridhjetë', 'dyzet', 'pesëdhjetë', 'gjashtëdhjetë', 'shtatëdhjetë', 'tetëdhjetë',
  'nëntëdhjetë']

function belowThousand(n) {
  const parts = []
  const hundreds = Math.floor(n / 100)
  const rest = n % 100
  if (hundreds) parts.push(`${UNITS[hundreds]}qind`)
  if (rest >= 10 && rest < 20) parts.push(TEENS[rest - 10])
  else {
    const tens = Math.floor(rest / 10)
    const unit = rest % 10
    if (tens && unit) parts.push(`${TENS[tens]} e ${UNITS[unit]}`)
    else if (tens) parts.push(TENS[tens])
    else if (unit) parts.push(UNITS[unit])
  }
  return parts.join(' e ')
}

/** An amount in Albanian words: 150 → "njëqind e pesëdhjetë", 1250 → "një mijë e dyqind e pesëdhjetë". */
export function numberWords(value) {
  const n = Number(value)
  if (!Number.isInteger(n) || n < 0 || n >= 1_000_000) return ''
  if (n === 0) return 'zero'
  const thousands = Math.floor(n / 1000)
  const rest = n % 1000
  const parts = []
  if (thousands) parts.push(`${belowThousand(thousands)} mijë`)
  if (rest) parts.push(belowThousand(rest))
  return parts.join(' e ')
}

/** A personal number / VIN in a list: "1006543229" → "10065****29". */
export function mask(value) {
  const text = String(value ?? '').replace(/\s/g, '')
  if (!text) return ''
  if (text.length <= 7) return '*'.repeat(text.length)
  return `${text.slice(0, 5)}****${text.slice(-2)}`
}

const filled = (value) => value !== null && value !== undefined && String(value).trim() !== ''

export const REQUIRED = {
  A: { pala: ['emri', 'mbiemri', 'nr_personal', 'vendbanimi', 'rruga'], automjeti: [] },
  B: { pala: ['biznesi', 'forma', 'nrb', 'adresa_selise'], automjeti: ['lloji', 'marka', 'ngjyra', 'vin', 'targat'] },
  C: { pala: ['emri', 'mbiemri', 'vendbanimi'], automjeti: ['lloji', 'marka', 'ngjyra', 'targat', 'vin'] },
  D: { pala: ['forma', 'biznesi', 'nrb', 'rruga', 'seli', 'pergjegjesi', 'nr_personal', 'urdhresa'], automjeti: [] },
}
const D_FIELDS = ['d_veprimi', 'd_pershkrimi', 'pv_meparshem_nr', 'pv_meparshem_data']

/** The required fields still empty ("pala.emri", "automjeti.vin", "shuma", …): "N fusha mungojnë". */
export function missingFields(v) {
  const required = REQUIRED[v.skenari]
  if (!required) return ['skenari']
  const party = v.pala ?? {}
  const vehicle = v.automjeti ?? {}
  const missing = [
    ...required.pala.filter((f) => !filled(party[f])).map((f) => `pala.${f}`),
    ...required.automjeti.filter((f) => !filled(vehicle[f])).map((f) => `automjeti.${f}`),
  ]
  if (v.skenari === 'D') missing.push(...D_FIELDS.filter((f) => !filled(v[f])))
  for (const field of ['nr_katalogut', 'neni_ndeshkues', 'shuma', 'data_vendimit']) if (!filled(v[field])) missing.push(field)
  if (!(v.arsyetimi ?? []).some(filled)) missing.push('arsyetimi')
  return missing
}

/** True when the amount lies in one of the ranges (none: any positive amount, to be verified). */
export function amountAllowed(amount, ranges) {
  const n = Number(amount)
  if (!Number.isInteger(n) || n <= 0) return false
  return !ranges?.length || ranges.some(([low, high]) => low <= n && n <= high)
}

export function rangeText(ranges) {
  return (ranges ?? []).map(([a, b]) => (a === b ? `${a} €` : `${a}–${b} €`)).join(', ')
}

/** "2026-12-22" → "22.12.2026" (sep "/" → "22/12/2026", the header line). */
export function docDate(iso, sep = '.') {
  if (!iso) return ''
  const [y, m, d] = String(iso).slice(0, 10).split('-')
  return d ? [d, m, y].join(sep) : String(iso)
}

/** Fills {dite_pagese} / {dite_ankese} of a template text. */
export function fillTemplate(text, template) {
  return String(text ?? '').replace(/\{([^{}]*)\}/g, (all, key) => (template?.[key] !== undefined ? String(template[key]) : all))
}

/* A run of text: { t, b, i, u, missing, field }. A missing value is shown as a line (highlighted in the preview). */
const run = (t, style = {}) => ({ t, ...style })
const value = (text, field) => (filled(text) ? run(String(text).trim(), { field }) : run(MISSING, { missing: true, field }))

/** Joins text pieces and values: strings stay as they are, [text, field] becomes a value. */
function runs(...pieces) {
  return pieces.flatMap((piece) => {
    if (piece === null || piece === false || piece === undefined) return []
    if (Array.isArray(piece)) return [value(piece[0], piece[1])]
    if (typeof piece === 'string') return [run(piece)]
    return [piece]
  })
}

const REGULATION = 'Rregulloren për Shërbimet Publike Komunale Nr. 155/13, datë 27.06.2013'
export const TEXTS = {
  republic: 'Republika e Kosovës',
  municipality: 'Komuna Vushtrri',
  directorate: 'Drejtoria për Inspektime',
  inspectorate: 'Inspektorati Komunal',
  title: 'V E N D I M',
  subtitle: 'Për ndëshkim me gjobë',
  suspicion: `sepse ekziston dyshimi i bazuar se i njëjti ka kryer kundërvajtje bazuar në ${REGULATION}.`,
  inForce: 'Vendimi hyn në fuqi ditën e nënshkrimit.',
  reasoning: 'A r s y e t i m',
  closing: 'Andaj, nga e gjithë kjo që u cek më lartë, u vendos si në dispozitivin e këtij vendimi.',
  paymentCopy: 'Me rastin e pagesës së gjobës, një kopje e fletëpagesës i dorëzohet Inspektoratit Komunal në Komunën e Vushtrrisë.',
  photos: 'Bashkëngjitur me vendim mund të gjeni foto-dëshmitë e vendit të ngjarjes.',
  advice: 'Këshillë Juridike:',
  note: 'Vërejtje:',
  signature: 'Inspektorati Komunal:',
  signLine: '______________',
}

const STREET_PREFIX = /^\s*(rr\.?|rruga)\s+/i

/** A street without its own "Rr." / "Rruga": the texts already say "në rrugën" / "rr." ("rr. Rr. …" before). */
export function streetName(value) {
  return typeof value === 'string' ? value.replace(STREET_PREFIX, '') : value
}

/** The fined party (point 1 of the dispositive) of each scenario. */
export function partyRuns(v) {
  const p = v.pala ?? {}
  const a = v.automjeti ?? {}
  const f = (key) => [key === 'rruga' ? streetName(p[key]) : p[key], `pala.${key}`]
  const car = (key) => [a[key], `automjeti.${key}`]
  if (v.skenari === 'A') {
    return runs('Kundër ', f('emri'), ' ', f('mbiemri'), ', me nr. të letërnjoftimit ', f('nr_personal'),
      ' të Republikës së Kosovës, me banim në ', f('vendbanimi'), ', komuna Vushtrri, në rrugën "', f('rruga'), '", ',
      TEXTS.suspicion)
  }
  if (v.skenari === 'B') {
    return runs('Kundër pronarit "', f('biznesi'), '" ', f('forma'), ' me nr. biznesi ', f('nrb'), ', adresa e selisë ',
      f('adresa_selise'), ', pronar i automjetit ', car('lloji'), ' ', car('marka'), ' me ngjyrë ', car('ngjyra'), ', NIA ',
      car('vin'), ' dhe me targa të regjistrimit ', car('targat'), ', ', TEXTS.suspicion)
  }
  if (v.skenari === 'C') {
    return runs('Kundër ', f('emri'), ' ', f('mbiemri'), ', me banim në ', f('vendbanimi'), ', pronar i automjetit ',
      car('lloji'), ' ', car('marka'), ', ngjyrë ', car('ngjyra'), ', me nr. të targave ', car('targat'),
      ', numri identifikues i automjetit ', car('vin'),
      filled(a.regjistrim_deri) && ', me regjistrim deri më ', filled(a.regjistrim_deri) && [docDate(a.regjistrim_deri), 'automjeti.regjistrim_deri'],
      filled(p.nr_personal) && ', me nr. personal ', filled(p.nr_personal) && f('nr_personal'),
      ', ', TEXTS.suspicion)
  }
  return runs('Kundër subjektit afarist ', f('forma'), ' "', f('biznesi'), '" (me NRB/Nr. fiskal ', f('nrb'), '), rr. ',
    f('rruga'), ', me seli në ', f('seli'), ', pronar/përgjegjës ', f('pergjegjesi'),
    ' (me nr. letërnjoftimi të Republikës së Kosovës ', f('nr_personal'),
    '), pasi ekziston dyshimi i bazuar se i njëjti ka kryer kundërvajtje duke mos e zbatuar urdhëresën e Inspektoratit ' +
      'Komunal të lëshuar përmes procesverbalit inspektues, për ', f('urdhresa'),
    ', në kundërshtim me Rregulloren për Shërbimet Publike Komunale Nr. 155/13.')
}

const D_ACTIONS = { nuk_ka_vepruar: 'nuk ka vepruar', pjeserisht: 'ka vepruar vetëm pjesërisht' }

/** The fixed paragraphs a decision may word on its own (STEP 39; the server's TEXT_KEYS), in document order. */
export const TEXT_BLOCKS = ['baza', 'pika-fuqia', 'andaj', 'fletepagesa', 'foto', 'keshilla', 'verejtje']

/** What each fixed paragraph says until the decision words it itself (vendim_gjobe_dokument.own_texts);
    keshilla / verejtje: the text after the bold label. */
export function defaultTexts(template) {
  const tpl = template ?? {}
  return {
    baza: fillTemplate(tpl.baza_ligjore, tpl),
    'pika-fuqia': TEXTS.inForce,
    andaj: TEXTS.closing,
    fletepagesa: TEXTS.paymentCopy,
    foto: TEXTS.photos,
    keshilla: fillTemplate(tpl.keshilla_juridike, tpl),
    verejtje: fillTemplate(tpl.verejtja, tpl),
  }
}

/** The decision's own wordings that differ from the template's (an unchanged or empty one is not its own). */
export function ownTexts(texts, standard) {
  return Object.fromEntries(
    Object.entries(texts ?? {}).filter(([key, text]) => filled(text) && TEXT_BLOCKS.includes(key) && String(text).trim() !== String(standard?.[key] ?? '').trim()),
  )
}

/** Every block of the document, in the official order (a → p). */
export function buildDocument(v, template) {
  const tpl = template ?? {}
  const own = Object.fromEntries(Object.entries(v.tekste ?? {}).filter(([, text]) => filled(text)))
  const standard = defaultTexts(tpl)
  // a fixed paragraph: the decision's own wording (clickable: it opens its field) or the template's
  const textOf = (key, style) => (key in own ? run(String(own[key]).trim(), { ...style, field: `tekste.${key}` }) : style ? run(standard[key], style) : standard[key])
  const isD = v.skenari === 'D'
  const amount = filled(v.shuma) ? String(v.shuma) : ''
  const words = amount ? numberWords(Number(v.shuma)) : ''
  const blocks = [
    { id: 'emblemat', kind: 'emblems' },
    { id: 'koka', kind: 'header', left: TEXTS.republic, right: TEXTS.municipality },
    { id: 'drejtoria', kind: 'center', text: TEXTS.directorate, size: 11 },
    { id: 'inspektorati', kind: 'center', text: TEXTS.inspectorate, size: 9 },
    { id: 'numri', kind: 'number', number: v.numri_shfaqur ?? `${tpl.prefiksi ?? ''} Nr. ___`, date: docDate(v.data_vendimit, '/') },
    { id: 'baza', kind: 'para', runs: runs(textOf('baza')) },
    { id: 'titulli', kind: 'title', text: TEXTS.title },
    { id: 'nentitulli', kind: 'subtitle', text: TEXTS.subtitle },
  ]
  let n = 1
  blocks.push({ id: 'pika-pala', kind: 'point', number: n++, runs: partyRuns(v) })
  if (isD) {
    blocks.push({
      id: 'pika-mosrespektimi', kind: 'point', number: n++,
      runs: runs('Gjatë kontrollit inspektues është konstatuar se subjekti ', [D_ACTIONS[v.d_veprimi], 'd_veprimi'],
        ' në zbatimin e urdhëresës së dhënë me procesverbal, ', [v.d_pershkrimi, 'd_pershkrimi'],
        ', gjë që paraqet mosrespektim të urdhrit zyrtar të organit kompetent.'),
    })
  }
  blocks.push({
    id: 'pika-gjoba', kind: 'point', number: n++,
    runs: runs(run('Shqiptohet gjoba', { b: true }), ' në shumë prej ', [amount, 'shuma'], ' € (', [words, 'shuma'],
      ' euro), të cilën gjobë është i obliguar ta paguajë në afat prej ', [tpl.dite_pagese, 'dite_pagese'],
      ' ditësh në llogarinë rrjedhëse të komunës ', [tpl.llogaria, 'llogaria'], ', konform Rregullores së lartcekur.'),
    after: filled(v.nr_fatures) ? runs(run(`Të bashkangjitur keni Faturën Nr ${String(v.nr_fatures).trim()}`, { i: true, field: 'nr_fatures' })) : null,
  })
  if (isD) {
    blocks.push({
      id: 'bashkengjitur-pv', kind: 'para',
      runs: runs('Bashkëngjitur këtij vendimi e keni: procesverbalin inspektues nr. ', [v.pv_meparshem_nr, 'pv_meparshem_nr'],
        ' i dt. ', [docDate(v.pv_meparshem_data), 'pv_meparshem_data'], v.foto_bashkangjitur ? ' dhe foto.' : '.'),
    })
  }
  blocks.push({ id: 'pika-fuqia', kind: 'point', number: n++, runs: runs(textOf('pika-fuqia')) })
  blocks.push({ id: 'arsyetim', kind: 'title', text: TEXTS.reasoning })
  const paragraphs = (v.arsyetimi ?? []).filter(filled)
  if (paragraphs.length === 0) blocks.push({ id: 'arsyetimi-0', kind: 'para', runs: [value('', 'arsyetimi')] })
  paragraphs.forEach((text, index) => blocks.push({ id: `arsyetimi-${index}`, kind: 'para', runs: runs(run(text, { field: `arsyetimi.${index}` })) }))
  blocks.push({ id: 'andaj', kind: 'para', runs: runs(textOf('andaj')) })
  blocks.push({ id: 'fletepagesa', kind: 'para', runs: runs(textOf('fletepagesa', { i: true, u: true })) })
  if (v.foto_bashkangjitur) blocks.push({ id: 'foto', kind: 'para', runs: runs(textOf('foto')) })
  blocks.push({ id: 'keshilla', kind: 'para', runs: runs(run(TEXTS.advice, { b: true }), ' ', textOf('keshilla')) })
  blocks.push({
    id: 'nenshkrimi', kind: 'signature',
    left: tpl.shperndarja ?? [],
    right: [TEXTS.signature, `${filled(v.nr_karteles_nenshkrimi) ? v.nr_karteles_nenshkrimi : ''}  ${TEXTS.signLine}`.trim()],
  })
  blocks.push({ id: 'verejtje', kind: 'para', runs: runs(run(TEXTS.note, { b: true, u: true }), ' ', textOf('verejtje')) })
  return blocks
}

/** The plain text of a block (tests and the Selenium order check). */
export function blockText(block) {
  if (block.runs) return block.runs.map((r) => r.t).join('') + (block.after ? `\n${block.after.map((r) => r.t).join('')}` : '')
  if (block.kind === 'header') return `${block.left} ${block.right}`
  if (block.kind === 'number') return `${block.number}\n${block.date}`
  if (block.kind === 'signature') return [...block.left, ...block.right].join('\n')
  return block.text ?? ''
}

/** "2 kopje: 1x1 Palës, 1x1 Arkivës" — the print reminder. */
export function copiesNote(template) {
  const lines = template?.shperndarja ?? []
  return `${lines.length} kopje: ${lines.join(', ')}`
}

// the official layout: page 2 opens with the payment-slip note (l), whatever the length of page 1
export const PAGE_BREAK_BEFORE = ['fletepagesa']

/** Greedy pagination of measured blocks: [[block ids of page 1], [page 2], …] — a block never splits;
    a block of `breakBefore` found still on page 1 starts page 2 (when a long reasoning has already
    flowed onto page 2, the note follows it there instead of leaving page 2 half empty). */
export function paginate(heights, pageHeight, breakBefore = PAGE_BREAK_BEFORE) {
  const pages = [[]]
  let used = 0
  for (const [id, height] of heights) {
    if (used > 0 && (used + height > pageHeight || (pages.length === 1 && breakBefore.includes(id)))) {
      pages.push([])
      used = 0
    }
    pages[pages.length - 1].push(id)
    used += height
  }
  return pages
}
