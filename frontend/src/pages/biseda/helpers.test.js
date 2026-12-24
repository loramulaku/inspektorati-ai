import { describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import {
  applyMention, canChange, dayLabel, fileProblem, mentionAt, mentionChoices, mentionedIds, merge, pieces, rows, typingText,
} from './helpers'
import { STOP_CODES, socketProtocols, socketUrl } from './useChatSocket'

const agim = { id: 2, emri: 'Agim', mbiemri: 'Berisha', role: 'inspektor' }
const besa = { id: 3, emri: 'Besa', mbiemri: 'Krasniqi', role: 'inspektor' }
const drita = { id: 1, emri: 'Drita', mbiemri: 'Gashi', role: 'drejtor' }
const members = [drita, agim, besa]

function message(id, author, created_at, extra = {}) {
  return { id, autori: author, created_at, teksti: `m${id}`, fshire: false, ndryshohet_deri: created_at, rastet: [], permendjet: [], ...extra }
}

describe('message text (STEP 31)', () => {
  it('turns the cases the server found into links and the mentioned people into mentions', () => {
    const text = 'Shih #VU-2026-0007 dhe #2026-0007, jo #VU-1999-9999. @Besa Krasniqi a e sheh? @Agim Berisha'
    const cases = [{ teksti: '#VU-2026-0007', id: 7 }, { teksti: '#2026-0007', id: 7 }]
    expect(pieces(text, cases, [besa])).toEqual([
      { type: 'text', text: 'Shih ' },
      { type: 'case', text: '#VU-2026-0007', id: 7 },
      { type: 'text', text: ' dhe ' },
      { type: 'case', text: '#2026-0007', id: 7 },
      { type: 'text', text: ', jo #VU-1999-9999. ' }, // not a case: plain text
      { type: 'mention', text: '@Besa Krasniqi', id: 3 },
      { type: 'text', text: ' a e sheh? @Agim Berisha' }, // Agim was not chosen: plain text
    ])
    expect(pieces('', [], [])).toEqual([])
  })
})

describe('the list', () => {
  const day1 = '2026-12-18T09:00:00'
  const day2 = '2026-12-20T08:00:00'

  it('merges updates by id, oldest first', () => {
    const list = [message(1, agim, day1), message(3, besa, day1)]
    const merged = merge(list, [message(2, agim, day1), { ...message(3, besa, day1), teksti: 'ndryshuar' }])
    expect(merged.map((m) => [m.id, m.teksti])).toEqual([[1, 'm1'], [2, 'm2'], [3, 'ndryshuar']])
  })

  it('puts a separator before each day and "Mesazhet e reja" before the first unread message of the others', () => {
    const list = [message(1, agim, day1), message(2, besa, day1), message(3, agim, day2), message(4, besa, day2)]
    // Agim read up to 1; message 3 is his own, so the first new one is Besa's message 2
    expect(rows(list, 1, agim.id).map((r) => r.kind)).toEqual(['day', 'message', 'new', 'message', 'day', 'message', 'message'])
    expect(rows(list, 4, agim.id).some((r) => r.kind === 'new')).toBe(false)
    expect(rows(list, 2, besa.id).map((r) => r.kind)).toEqual(['day', 'message', 'message', 'day', 'new', 'message', 'message'])
  })

  it('labels the days: today, yesterday, then the date', () => {
    const t = i18n.getFixedT('sq')
    const today = new Date(2026, 11, 20, 15)
    expect(dayLabel(t, '2026-12-20T08:00:00', today)).toBe('Sot')
    expect(dayLabel(t, '2026-12-19T23:00:00', today)).toBe('Dje')
    expect(dayLabel(t, '2026-12-18T09:00:00', today)).toMatch(/^18 \S+ 2026$/)
  })
})

describe('edit / delete window', () => {
  it('is only for one\'s own, not deleted message, until the time the server gave', () => {
    const until = '2026-12-20T10:05:00'
    const own = message(1, agim, '2026-12-20T10:00:00', { ndryshohet_deri: until })
    const before = new Date('2026-12-20T10:04:59').getTime()
    const after = new Date('2026-12-20T10:05:01').getTime()
    expect(canChange(own, agim.id, before)).toBe(true)
    expect(canChange(own, agim.id, after)).toBe(false)
    expect(canChange(own, besa.id, before)).toBe(false)
    expect(canChange({ ...own, fshire: true }, agim.id, before)).toBe(false)
  })
})

describe('@ mentions', () => {
  it('finds the "@…" being typed and offers the matching members, not oneself', () => {
    expect(mentionAt('Përshëndetje @Be', 16)).toEqual({ start: 13, query: 'Be' })
    expect(mentionAt('@Agim Ber', 9)).toEqual({ start: 0, query: 'Agim Ber' })
    expect(mentionAt('email@domain', 12)).toBeNull() // not after a space
    expect(mentionAt('@Agim Berisha tani', 18)).toBeNull()
    expect(mentionChoices(members, 'b', agim.id).map((m) => m.id)).toEqual([3])
    expect(mentionChoices(members, '', agim.id).map((m) => m.id)).toEqual([1, 3])
  })

  it('writes the full name and keeps only the people still named in the text', () => {
    const typed = 'Takim @Be sot'
    const next = applyMention(typed, 9, { start: 6, query: 'Be' }, besa)
    expect(next).toEqual({ text: 'Takim @Besa Krasniqi  sot', caret: 21 })
    expect(mentionedIds(next.text, [besa, agim])).toEqual([3])
  })
})

describe('attachments and the socket', () => {
  it('allows JPG, PNG and PDF within the limit', () => {
    expect(fileProblem({ name: 'foto.png', type: 'image/png', size: 1000 }, 10)).toBeNull()
    expect(fileProblem({ name: 'pv.pdf', type: 'application/pdf', size: 1000 }, 10)).toBeNull()
    expect(fileProblem({ name: 'anim.gif', type: 'image/gif', size: 1000 }, 10)).toBe('chat.fileType')
    expect(fileProblem({ name: 'foto.jpg', type: 'image/jpeg', size: 11 * 1024 * 1024 }, 10)).toBe('chat.fileTooBig')
  })

  it('opens the socket on the API host, wss for https, with the token in the protocols and not the URL', () => {
    expect(socketUrl('http://localhost:8000')).toBe('ws://localhost:8000/biseda/ws')
    expect(socketUrl('https://api.example.org')).toBe('wss://api.example.org/biseda/ws')
    expect(socketProtocols('abc.def-g_h')).toEqual(['inspektorati', 'bearer.abc.def-g_h'])
  })
})

describe('the socket stops only when refused (STEP 36)', () => {
  it('stops on "not in the group" and "not an allowed origin"; any other close reconnects', () => {
    expect(STOP_CODES).toEqual([4403, 4408])
    for (const code of [1000, 1001, 1006, 1011, 4401]) expect(STOP_CODES).not.toContain(code)
  })
  it('has the reconnecting, refused and failed-send texts in every language', async () => {
    for (const lng of ['sq', 'en', 'sr']) {
      const t = i18n.getFixedT(lng)
      for (const key of ['chat.reconnecting', 'chat.refused', 'chat.retry']) expect(t(key)).not.toBe(key)
      expect(t('chat.sendFailed', { reason: 'X' })).toContain('X')
    }
    expect(i18n.getFixedT('sq')('chat.reconnecting')).toBe('Po rilidhet…')
  })
})

describe('grouped by sender, typing (STEP 37)', () => {
  it('shows the name and avatar on the first message of a run of one sender within 5 minutes', () => {
    const list = [
      message(1, agim, '2026-12-18T09:00:00'), message(2, agim, '2026-12-18T09:03:00'), // one run
      message(3, agim, '2026-12-18T09:09:00'), // more than 5 minutes later: a new run
      message(4, besa, '2026-12-18T09:10:00'), message(5, agim, '2026-12-18T09:11:00'),
      message(6, agim, '2026-12-19T09:11:30'), // another day: a new run
    ]
    const shown = rows(list, null, agim.id).filter((r) => r.kind === 'message').map((r) => [r.message.id, r.first, r.mine])
    expect(shown).toEqual([[1, true, true], [2, false, true], [3, true, true], [4, true, false], [5, true, true], [6, true, true]])
    // "Mesazhet e reja" starts a new run too
    const unread = rows([message(1, besa, '2026-12-18T09:00:00'), message(2, besa, '2026-12-18T09:01:00')], 1, agim.id)
    expect(unread.filter((r) => r.kind === 'message').map((r) => r.first)).toEqual([true, true])
  })

  it('gives every row its own key, even when a date runs back (STEP 37)', () => {
    const list = [message(1, agim, '2026-12-17T09:00:00'), message(2, besa, '2026-12-23T17:12:00'),
      message(3, drita, '2026-12-17T08:05:00')]
    const keys = rows(list, null, agim.id).map((r) => r.key)
    expect(new Set(keys).size).toBe(keys.length)
    expect(keys).toEqual(['day-1', 'm-1', 'day-2', 'm-2', 'day-3', 'm-3'])
  })

  it('says who is typing', () => {
    const t = i18n.getFixedT('sq')
    expect(typingText(t, [])).toBe('')
    expect(typingText(t, ['Agim Berisha'])).toBe('Agim Berisha po shkruan…')
    expect(typingText(t, ['Agim Berisha', 'Besa Krasniqi'])).toBe('Agim Berisha dhe Besa Krasniqi po shkruajnë…')
    expect(typingText(t, ['A', 'B', 'C'])).toBe('Disa persona po shkruajnë…')
  })
})
