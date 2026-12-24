import { ArrowDown, MessagesSquare, Search, Users } from 'lucide-react'
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { useAuth } from '../../auth/useAuth'
import AppShell from '../../components/AppShell'
import { Alert, Button, EmptyState, IconButton, Loading, useConfirm } from '../../components/ui'
import { dayLabel, fileProblem, fullName, mentionedIds, merge, rows, typingText } from './helpers'
import { Composer, Members, Message, PinnedBar, SearchPanel } from './parts'
import { setUnread } from './unread'
import useChatSocket from './useChatSocket'

/* "Biseda e ekipit" (/biseda, STEP 31): the group chat "Drejtoria e Inspekcionit" of the director
   and the inspectors. Real time over the WebSocket; while it is down the page polls every 5 s.
   History loads upwards as you scroll; a day separator and "Mesazhet e reja" mark the list. */

const POLL_MS = 5000
const MEMBERS_MS = 60000
const NEAR_BOTTOM_PX = 120
const TYPING_SHOWN_MS = 4000 // "po shkruan…" stays this long after the last signal
const TYPING_SEND_MS = 2500 // the page tells the others at most this often

export default function Biseda() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const isDirector = user.role === 'drejtor'
  const [group, setGroup] = useState(null)
  const [messages, setMessages] = useState(null)
  const [hasMore, setHasMore] = useState(false)
  const [readUpTo, setReadUpTo] = useState(null)
  const [pinned, setPinned] = useState([])
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const [sendError, setSendError] = useState('') // a failed send: shown with "Provo përsëri" (STEP 36)
  const resend = useRef(null) // the composer's send, with its text and file kept
  const [showSearch, setShowSearch] = useState(false)
  const [showMembers, setShowMembers] = useState(false)
  const [highlight, setHighlight] = useState(null)
  const [now, setNow] = useState(() => Date.now())
  const [typing, setTyping] = useState({}) // who is typing: id → until when (ms)
  const [unseen, setUnseen] = useState(0) // new messages that arrived while scrolled up
  const [away, setAway] = useState(false) // scrolled up from the newest messages
  const typedAt = useRef(0)
  const [ask, confirmDialog] = useConfirm()
  const list = useRef(null)
  const since = useRef(null) // the server time of the last answer (polling)
  const loadingOlder = useRef(false)
  const keepScroll = useRef(null)
  const stickToBottom = useRef(true)
  const opened = useRef(false) // the first page has been shown

  const lastId = messages?.length ? messages[messages.length - 1].id : 0

  const loadPinned = useCallback(() => api.get('/biseda/ngulura').then(({ data }) => setPinned(data)).catch(() => {}), [])
  const loadMembers = useCallback(() => api.get('/biseda/anetaret').then(({ data }) => setGroup(data)).catch(() => {}), [])

  // the first page, the members and the pinned announcements
  useEffect(() => {
    Promise.all([api.get('/biseda/mesazhet'), api.get('/biseda/anetaret'), api.get('/biseda/ngulura')])
      .then(([page, members, pins]) => {
        setMessages(page.data.mesazhet)
        setHasMore(page.data.ka_me_shume)
        setReadUpTo(page.data.lexuar_deri)
        since.current = page.data.koha
        setGroup(members.data)
        setPinned(pins.data)
      })
      .catch((err) => setError(errorMessage(err)))
  }, [])

  // the 5-minute edit window and "online" are refreshed now and then
  useEffect(() => {
    const clockTimer = setInterval(() => setNow(Date.now()), 15000)
    const membersTimer = setInterval(loadMembers, MEMBERS_MS)
    return () => {
      clearInterval(clockTimer)
      clearInterval(membersTimer)
    }
  }, [loadMembers])

  const receive = useCallback((incoming) => {
    if (!incoming.length) return
    setMessages((current) => (current ? merge(current, incoming) : current))
    if (incoming.some((m) => m.ngulur || m.fshire) || pinned.some((p) => incoming.some((m) => m.id === p.id))) loadPinned()
  }, [loadPinned, pinned])

  const { state: link, send: sendSocket } = useChatSocket((event) => {
    if (event.lloji === 'prania') {
      setGroup((g) => g && { ...g, anetaret: g.anetaret.map((m) => (m.id === event.perdoruesi_id ? { ...m, online: event.online } : m)) })
      return
    }
    if (event.lloji === 'shkruan') {
      if (event.perdoruesi_id !== user.id) setTyping((current) => ({ ...current, [event.perdoruesi_id]: Date.now() + TYPING_SHOWN_MS }))
      return
    }
    if (event.mesazhi) {
      if (event.lloji === 'i_ri') {
        stickToBottom.current = isNearBottom()
        const author = event.mesazhi.autori.id
        setTyping(({ [author]: _gone, ...rest }) => rest) // they sent it: no longer typing
        if (!stickToBottom.current && author !== user.id) setUnseen((n) => n + 1)
      }
      receive([event.mesazhi])
    }
  })

  // "po shkruan…" fades out on its own
  useEffect(() => {
    if (!Object.keys(typing).length) return undefined
    const timer = setInterval(() => {
      const at = Date.now()
      setTyping((current) => Object.fromEntries(Object.entries(current).filter(([, until]) => until > at)))
    }, 1000)
    return () => clearInterval(timer)
  }, [typing])

  function typed() {
    const at = Date.now()
    if (at - typedAt.current < TYPING_SEND_MS) return
    typedAt.current = at
    sendSocket('shkruan')
  }
  const connected = link === 'live'

  // polling while the socket is down
  useEffect(() => {
    if (connected || messages === null) return undefined
    const timer = setInterval(() => {
      api.get('/biseda/te-reja', { params: { pas: lastId, ndryshuar_pas: since.current ?? undefined } })
        .then(({ data }) => {
          since.current = data.koha
          if (data.mesazhet.length) {
            stickToBottom.current = isNearBottom()
            const fresh = data.mesazhet.filter((m) => m.autori.id !== user.id).length
            if (!stickToBottom.current && fresh) setUnseen((n) => n + fresh)
          }
          receive([...data.mesazhet, ...data.ndryshuar])
        })
        .catch(() => {})
    }, POLL_MS)
    return () => clearInterval(timer)
  }, [connected, lastId, messages, receive, user.id])

  // back on the socket: what was missed meanwhile
  const wasConnected = useRef(false)
  useEffect(() => {
    if (connected && !wasConnected.current && messages !== null && since.current) {
      api.get('/biseda/te-reja', { params: { pas: lastId, ndryshuar_pas: since.current } })
        .then(({ data }) => {
          since.current = data.koha
          receive([...data.mesazhet, ...data.ndryshuar])
        })
        .catch(() => {})
    }
    wasConnected.current = connected
  }, [connected, lastId, messages, receive])

  function isNearBottom() {
    const el = list.current
    return !el || el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM_PX
  }

  // scrolling: keep the place after loading older messages; follow new ones when at the bottom
  useLayoutEffect(() => {
    const el = list.current
    if (!el || !messages) return
    if (!opened.current) {
      // on open (STEP 34): the newest messages; when the unread ones do not fit, "Mesazhet e reja"
      // at the top instead, so the first unread message is the first one read
      opened.current = true
      const separator = el.querySelector('[data-testid=new-separator]')
      const offset = separator ? separator.getBoundingClientRect().top - el.getBoundingClientRect().top + el.scrollTop : null
      if (offset !== null && el.scrollHeight - offset > el.clientHeight) {
        el.scrollTop = Math.max(0, offset - 8)
        stickToBottom.current = false
        return
      }
      el.scrollTop = el.scrollHeight
    } else if (keepScroll.current !== null) {
      el.scrollTop = el.scrollHeight - keepScroll.current
      keepScroll.current = null
    } else if (stickToBottom.current) {
      el.scrollTop = el.scrollHeight
    }
  }, [messages])

  // what is seen is read: the sidebar badge follows
  useEffect(() => {
    if (!lastId || document.visibilityState === 'hidden' || !stickToBottom.current) return
    api.post('/biseda/lexuar', { id: lastId }).then(({ data }) => setUnread(data.pa_lexuar)).catch(() => {})
  }, [lastId])

  function onScroll() {
    const el = list.current
    stickToBottom.current = isNearBottom()
    setAway(!stickToBottom.current)
    if (stickToBottom.current) setUnseen(0)
    if (stickToBottom.current && lastId) {
      api.post('/biseda/lexuar', { id: lastId }).then(({ data }) => setUnread(data.pa_lexuar)).catch(() => {})
    }
    if (el.scrollTop < 80 && hasMore && !loadingOlder.current) loadOlder()
  }

  function toBottom() {
    const el = list.current
    if (!el) return
    stickToBottom.current = true
    setUnseen(0)
    setAway(false)
    el.scrollTo({ top: el.scrollHeight, behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  }

  function loadOlder() {
    if (!messages?.length) return Promise.resolve(false)
    loadingOlder.current = true
    return api.get('/biseda/mesazhet', { params: { para: messages[0].id } })
      .then(({ data }) => {
        keepScroll.current = list.current ? list.current.scrollHeight - list.current.scrollTop : null
        stickToBottom.current = false
        setMessages((current) => merge(current, data.mesazhet))
        setHasMore(data.ka_me_shume)
        return data.ka_me_shume
      })
      .catch((err) => {
        setError(errorMessage(err))
        return false
      })
      .finally(() => {
        loadingOlder.current = false
      })
  }

  // a search result or a pinned announcement: load older pages until it is there, then show it
  async function jump(id) {
    setShowSearch(false)
    let more = hasMore
    let oldest = messages?.[0]?.id ?? 0
    let guard = 0
    while (id < oldest && more && guard < 30) {
      const { data } = await api.get('/biseda/mesazhet', { params: { para: oldest } })
      setMessages((current) => merge(current, data.mesazhet))
      more = data.ka_me_shume
      setHasMore(more)
      oldest = data.mesazhet[0]?.id ?? oldest
      guard += 1
    }
    stickToBottom.current = false
    setHighlight(id)
    requestAnimationFrame(() => document.getElementById(`mesazh-${id}`)?.scrollIntoView({ block: 'center', behavior: 'smooth' }))
    setTimeout(() => setHighlight(null), 2500)
  }

  async function send(text, chosen, file) {
    if (file) {
      const problem = fileProblem(file, group?.max_mb ?? 10)
      if (problem) {
        setError(t(problem, { mb: group?.max_mb ?? 10 }))
        return false
      }
    }
    const form = new FormData()
    form.append('teksti', text)
    form.append('permendjet', JSON.stringify(mentionedIds(text, chosen)))
    if (file) form.append('skedari', file)
    setSending(true)
    setError('')
    setSendError('')
    try {
      const { data } = await api.post('/biseda/mesazhet', form)
      stickToBottom.current = true
      receive([data])
      return true
    } catch (err) {
      // never silent: the reason, and "Provo përsëri" sends the same text and file again (the composer keeps them)
      const code = err.response?.data?.code
      setSendError(code === 'chat_file_too_big' ? t('chat.fileTooBig', { mb: group?.max_mb ?? 10 }) : errorMessage(err))
      return false
    } finally {
      setSending(false)
    }
  }

  async function edit(message, text) {
    try {
      const mentioned = (group?.anetaret ?? []).filter((m) => text.toLowerCase().includes(`@${m.emri} ${m.mbiemri}`.toLowerCase()))
      const { data } = await api.patch(`/biseda/mesazhet/${message.id}`, { teksti: text, permendjet: mentionedIds(text, mentioned) })
      receive([data])
      return true
    } catch (err) {
      setError(errorMessage(err))
      return false
    }
  }

  async function remove(message) {
    const ok = await ask({ title: t('chat.deleteTitle'), text: t('chat.deleteText'), confirmLabel: t('chat.delete') })
    if (!ok) return
    try {
      const { data } = await api.delete(`/biseda/mesazhet/${message.id}`)
      receive([data])
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  async function pin(message, on) {
    try {
      const { data } = on ? await api.post(`/biseda/mesazhet/${message.id}/ngulur`) : await api.delete(`/biseda/mesazhet/${message.id}/ngulur`)
      receive([data])
      loadPinned()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const members = group?.anetaret ?? []
  const me = { id: user.id }
  const typists = Object.keys(typing).map((id) => members.find((m) => m.id === Number(id))).filter(Boolean).map(fullName)

  return (
    <AppShell title={t('chat.title')} subtitle={group ? t('chat.subtitle', { group: group.emri, count: members.length }) : undefined} section="nav.chat" fill>
      {confirmDialog}
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      {sendError && (
        <div className="flex flex-wrap items-center gap-2" data-testid="send-error">
          <div className="min-w-0 flex-1">
            <Alert onClose={() => setSendError('')}>{t('chat.sendFailed', { reason: sendError })}</Alert>
          </div>
          <Button variant="secondary" size="sm" onClick={() => resend.current?.()} disabled={sending} data-testid="send-retry">
            {t('chat.retry')}
          </Button>
        </div>
      )}
      <div className="flex min-h-0 flex-1 overflow-hidden rounded-card border border-line bg-surface shadow-card" data-testid="chat">
        <section className="flex min-h-0 min-w-0 flex-1 flex-col">
          <div className="flex shrink-0 items-center gap-2 border-b border-line px-3 py-2 sm:px-4">
            <MessagesSquare size={18} className="text-primary" aria-hidden="true" />
            <span className="truncate text-card-title font-bold text-ink">{group?.emri ?? t('chat.title')}</span>
            <span
              className={`ml-1 h-2 w-2 shrink-0 rounded-full ${connected ? 'bg-success' : 'bg-warning'}`}
              title={connected ? t('chat.live') : link === 'refused' ? t('chat.refused') : t('chat.polling')}
              data-testid="connection"
              data-live={connected}
              data-state={link}
            />
            {link === 'reconnecting' && (
              <span role="status" className="shrink-0 text-caption font-semibold text-warning" title={t('chat.polling')} data-testid="reconnecting">
                {t('chat.reconnecting')}
              </span>
            )}
            {link === 'refused' && (
              <span role="status" className="min-w-0 truncate text-caption font-semibold text-warning" title={t('chat.refused')} data-testid="refused">
                {t('chat.refused')}
              </span>
            )}
            <span className="flex-1" />
            <IconButton label={t('chat.search')} onClick={() => setShowSearch((v) => !v)} data-testid="open-search">
              <Search size={17} />
            </IconButton>
            <IconButton label={t('chat.members', { count: members.length })} onClick={() => setShowMembers(true)} className="lg:hidden" align="end" data-testid="open-members">
              <Users size={17} />
            </IconButton>
          </div>
          {showSearch && <SearchPanel onJump={jump} onClose={() => setShowSearch(false)} />}
          <PinnedBar pinned={pinned} isDirector={isDirector} onUnpin={(m) => pin(m, false)} onJump={jump} />
          <div className="relative flex min-h-0 flex-1 flex-col">
          {/* the keyboard reaches the list to scroll it (STEP 37, axe scrollable-region-focusable) */}
          <div ref={list} onScroll={onScroll} role="log" tabIndex={0} aria-label={t('chat.messagesLabel')}
            className="flex min-h-0 flex-1 flex-col overflow-x-hidden overflow-y-auto px-2 py-3 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary sm:px-3" data-testid="chat-list">
            {messages === null && !error && <Loading className="px-2" />}
            {hasMore && <div className="py-2 text-center text-caption text-ink-2">{t('chat.loadingOlder')}</div>}
            {messages?.length === 0 && (
              <div className="m-auto max-w-sm">
                <EmptyState icon={MessagesSquare} title={t('chat.empty')} hint={t('chat.emptyHint')} testid="chat-empty" />
              </div>
            )}
            {messages && rows(messages, readUpTo, user.id).map((row) => {
              if (row.kind === 'day') {
                return (
                  <div key={row.key} className="my-2 flex items-center gap-3 px-2" data-testid="day-separator">
                    <span className="h-px flex-1 bg-line" />
                    <span className="text-caption font-semibold text-ink-2">{dayLabel(t, row.date)}</span>
                    <span className="h-px flex-1 bg-line" />
                  </div>
                )
              }
              if (row.kind === 'new') {
                return (
                  <div key={row.key} className="my-1 flex items-center gap-3 px-2" data-testid="new-separator">
                    <span className="h-px flex-1 bg-danger/40" />
                    <span className="text-caption font-semibold text-danger">{t('chat.newMessages')}</span>
                    <span className="h-px flex-1 bg-danger/40" />
                  </div>
                )
              }
              return (
                <Message
                  key={row.key}
                  message={row.message}
                  first={row.first}
                  me={me}
                  members={members}
                  isDirector={isDirector}
                  highlighted={highlight === row.message.id}
                  onEdit={edit}
                  onDelete={remove}
                  onPin={pin}
                  now={now}
                />
              )
            })}
          </div>
          {away && (
            <button
              type="button"
              onClick={toBottom}
              className="absolute right-4 bottom-3 z-10 inline-flex items-center gap-1.5 rounded-pill border border-line bg-surface px-3 py-2 text-meta font-semibold text-ink shadow-card hover:border-line-strong"
              aria-label={unseen ? `${t('chat.toBottom')}: ${t('chat.newCount', { count: unseen })}` : t('chat.toBottom')}
              data-testid="to-bottom"
              data-count={unseen}
            >
              <ArrowDown size={15} aria-hidden="true" />
              {unseen > 0 && <span className="rounded-pill bg-primary px-1.5 text-caption text-white">{t('chat.newCount', { count: unseen })}</span>}
            </button>
          )}
          </div>
          <p className="h-5 shrink-0 truncate px-4 text-caption text-ink-2 italic" aria-live="polite" data-testid="typing">
            {typingText(t, typists)}
          </p>
          <Composer members={members} me={me} maxMb={group?.max_mb ?? 10} onSend={send} sending={sending} resendRef={resend} onTyping={typed} />
        </section>
        <aside className="hidden w-[260px] shrink-0 border-l border-line lg:block">
          <Members members={members} />
        </aside>
      </div>
      {showMembers && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-ink/40" onClick={() => setShowMembers(false)} aria-hidden="true" />
          <div className="absolute inset-y-0 right-0 w-[280px] max-w-[85vw] bg-surface shadow-card">
            <Members members={members} onClose={() => setShowMembers(false)} />
          </div>
        </div>
      )}
    </AppShell>
  )
}
