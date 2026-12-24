/* Pure helpers of "Biseda e ekipit" (STEP 31): the text of a message as pieces (case links,
   mentions), merging updates, the day separators and "Mesazhet e reja", the 5-minute window and
   the @ autocomplete. */

// "#VU-2026-0007" or "#2026-0007" (the server says which ones are cases: message.rastet)
const CASE_LINK = /#((?:VU-)?\d{4}-\d{4,})(?!\d)/gi

export function fullName(person) {
  return `${person?.emri ?? ''} ${person?.mbiemri ?? ''}`.trim()
}

/** The message text as pieces: {type: 'text' | 'case' | 'mention', text, id?}. A "#…" is a link only
    when the server found that case; "@Emri Mbiemri" only for the people the message mentions. */
export function pieces(text, cases = [], mentioned = []) {
  if (!text) return []
  const caseByText = new Map(cases.map((c) => [c.teksti.toUpperCase(), c]))
  const marks = []
  for (const match of text.matchAll(CASE_LINK)) {
    const found = caseByText.get(match[0].toUpperCase())
    if (found) marks.push({ start: match.index, end: match.index + match[0].length, type: 'case', id: found.id })
  }
  const lowered = text.toLowerCase()
  for (const person of mentioned) {
    const label = `@${fullName(person)}`
    let from = 0
    for (;;) {
      const at = lowered.indexOf(label.toLowerCase(), from)
      if (at < 0) break
      marks.push({ start: at, end: at + label.length, type: 'mention', id: person.id })
      from = at + label.length
    }
  }
  marks.sort((a, b) => a.start - b.start)
  const result = []
  let position = 0
  for (const mark of marks) {
    if (mark.start < position) continue // overlapping: the first one wins
    if (mark.start > position) result.push({ type: 'text', text: text.slice(position, mark.start) })
    result.push({ type: mark.type, text: text.slice(mark.start, mark.end), id: mark.id })
    position = mark.end
  }
  if (position < text.length) result.push({ type: 'text', text: text.slice(position) })
  return result
}

/** Messages merged by id (an update replaces the old copy), oldest first. */
export function merge(list, incoming) {
  const byId = new Map(list.map((m) => [m.id, m]))
  for (const message of incoming) byId.set(message.id, message)
  return [...byId.values()].sort((a, b) => a.id - b.id)
}

export function dayKey(iso) {
  const date = new Date(iso)
  return `${date.getFullYear()}-${date.getMonth() + 1}-${date.getDate()}`
}

/** The list as rows to draw: {kind: 'day', key, date} before each new day, {kind: 'new'} before the
    first unread message of the others, {kind: 'message', message}. */
export const GROUP_GAP_MS = 5 * 60 * 1000

/** The list's rows: day separators, "Mesazhet e reja", and the messages — each with `mine` and `first`
    (STEP 37: the first of a run of one sender's messages within 5 minutes shows the name and avatar). */
export function rows(messages, readUpTo, myId) {
  const result = []
  let lastDay = null
  let newShown = readUpTo == null
  let previous = null
  for (const message of messages) {
    const day = dayKey(message.created_at)
    if (day !== lastDay) {
      // the key is the day's first message: a day can show twice if a date ever runs back (STEP 37)
      result.push({ kind: 'day', key: `day-${message.id}`, date: message.created_at })
      lastDay = day
      previous = null
    }
    if (!newShown && message.id > readUpTo && message.autori.id !== myId) {
      result.push({ kind: 'new', key: 'new' })
      newShown = true
      previous = null
    }
    const first = !previous || previous.autori.id !== message.autori.id ||
      new Date(message.created_at) - new Date(previous.created_at) > GROUP_GAP_MS
    result.push({ kind: 'message', key: `m-${message.id}`, message, first, mine: message.autori.id === myId })
    previous = message
  }
  return result
}

/** "Agim po shkruan…" / "Agim dhe Besa po shkruajnë…" / "Disa persona po shkruajnë…" (or ''). */
export function typingText(t, names) {
  if (!names.length) return ''
  if (names.length === 1) return t('chat.typingOne', { name: names[0] })
  if (names.length === 2) return t('chat.typingTwo', { a: names[0], b: names[1] })
  return t('chat.typingMany')
}

/** "Sot" / "Dje" / the date, for a day separator. */
export function dayLabel(t, iso, today = new Date()) {
  const date = new Date(iso)
  const start = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  const days = Math.round((start(today) - start(date)) / 86400000)
  if (days === 0) return t('chat.today')
  if (days === 1) return t('chat.yesterday')
  const months = t('dates.months', { returnObjects: true })
  const month = Array.isArray(months) ? months[date.getMonth()] : date.getMonth() + 1
  return `${date.getDate()} ${month} ${date.getFullYear()}`
}

export function clock(iso) {
  const date = new Date(iso)
  return `${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
}

/** The author may still edit / delete it (the server decides too: 5 minutes). */
export function canChange(message, myId, now = Date.now()) {
  return !message.fshire && message.autori.id === myId && now < new Date(message.ndryshohet_deri).getTime()
}

/** The "@…" being typed just before the caret, or null: {start, query}. */
export function mentionAt(text, caret) {
  const before = text.slice(0, caret)
  const match = before.match(/(^|\s)@([^\s@]*(?: [^\s@]*)?)$/u)
  if (!match) return null
  return { start: before.length - match[2].length - 1, query: match[2] }
}

/** The members whose name starts with (or contains) the query, not oneself. */
export function mentionChoices(members, query, myId, limit = 6) {
  const q = query.trim().toLowerCase()
  return members
    .filter((m) => m.id !== myId)
    .filter((m) => !q || fullName(m).toLowerCase().includes(q))
    .sort((a, b) => Number(!fullName(b).toLowerCase().startsWith(q)) - Number(!fullName(a).toLowerCase().startsWith(q)))
    .slice(0, limit)
}

/** The text with the "@query" replaced by "@Emri Mbiemri " and where the caret goes. */
export function applyMention(text, caret, mention, person) {
  const label = `@${fullName(person)} `
  const next = text.slice(0, mention.start) + label + text.slice(caret)
  return { text: next, caret: mention.start + label.length }
}

/** The ids of the chosen people still named in the text (an edited-out name is no mention). */
export function mentionedIds(text, chosen) {
  const lowered = text.toLowerCase()
  return chosen.filter((p) => lowered.includes(`@${fullName(p)}`.toLowerCase())).map((p) => p.id)
}

export const ALLOWED_TYPES = ['image/jpeg', 'image/png', 'application/pdf']

/** null when the file may be sent; else the i18n key of why not (the server checks the content too). */
export function fileProblem(file, maxMb) {
  if (!ALLOWED_TYPES.includes(file.type) && !/\.(jpe?g|png|pdf)$/i.test(file.name)) return 'chat.fileType'
  if (file.size > maxMb * 1024 * 1024) return 'chat.fileTooBig'
  return null
}
