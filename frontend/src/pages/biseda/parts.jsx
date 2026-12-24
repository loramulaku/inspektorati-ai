import { ChevronDown, ChevronUp, FileText, Paperclip, Pencil, Pin, PinOff, SendHorizontal, Trash2, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import { Button, IconButton, Pill } from '../../components/ui'
import { dateTime } from '../../utils/date'
import { openFile } from '../../utils/download'
import { applyMention, canChange, clock, fullName, mentionAt, mentionChoices, pieces } from './helpers'

/* The pieces of "Biseda e ekipit" (STEP 31): a message, the composer with the @ autocomplete, the
   members, the pinned announcements and the search. */

function initials(person) {
  return `${person?.emri?.[0] ?? ''}${person?.mbiemri?.[0] ?? ''}`.toUpperCase()
}

export function Avatar({ person, online, size = 'h-9 w-9' }) {
  return (
    <span className={`relative flex ${size} shrink-0 items-center justify-center rounded-full bg-primary-tint text-meta font-bold text-primary`}>
      {initials(person)}
      {online !== undefined && (
        <span
          className={`absolute -right-0.5 -bottom-0.5 h-3 w-3 rounded-full border-2 border-surface ${online ? 'bg-success' : 'bg-line-strong'}`}
          data-testid={online ? 'online' : 'offline'}
        />
      )}
    </span>
  )
}

/** The text with case chips and highlighted mentions. */
export function MessageText({ message, members }) {
  const mentioned = (message.permendjet ?? []).map((id) => members.find((m) => m.id === id)).filter(Boolean)
  return (
    <p className="text-body break-words whitespace-pre-wrap text-ink">
      {pieces(message.teksti, message.rastet, mentioned).map((piece, index) => {
        if (piece.type === 'case') {
          return (
            <Link
              key={index}
              to={`/kerkesat/${piece.id}/kategorizim`}
              className="mx-0.5 inline-flex items-center rounded-pill bg-primary-tint px-2 py-0.5 text-meta font-semibold text-primary hover:underline"
              data-testid="case-chip"
            >
              {piece.text}
            </Link>
          )
        }
        if (piece.type === 'mention') {
          return <span key={index} className="font-semibold text-primary" data-testid="mention">{piece.text}</span>
        }
        return <span key={index}>{piece.text}</span>
      })}
    </p>
  )
}

/** A photo shown inline (fetched with the session, as every file); a PDF as a chip. */
function Attachment({ file }) {
  const { t } = useTranslation()
  const [url, setUrl] = useState(null)
  const isPhoto = file.lloji === 'foto'
  useEffect(() => {
    if (!isPhoto) return undefined
    let objectUrl = null
    let live = true
    api.get(`/attachments/${file.id}/download`, { responseType: 'blob' })
      .then(({ data }) => {
        objectUrl = URL.createObjectURL(data)
        if (live) setUrl(objectUrl)
      })
      .catch(() => {})
    return () => {
      live = false
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [file.id, isPhoto])
  const open = () => openFile(`/attachments/${file.id}/download`).catch(() => {})
  if (isPhoto) {
    return (
      <button type="button" onClick={open} className="mt-1 block w-fit max-w-full overflow-hidden rounded-item border border-line" title={file.emri} data-testid="chat-photo">
        {url ? <img src={url} alt={file.emri} className="max-h-60 max-w-full object-contain sm:max-w-[320px]" /> : <span className="block h-24 w-40 bg-sunken" />}
      </button>
    )
  }
  return (
    <button
      type="button"
      onClick={open}
      className="mt-1 inline-flex max-w-full items-center gap-2 rounded-item border border-line bg-sunken px-3 py-2 text-meta font-semibold text-ink hover:border-primary"
      data-testid="chat-file"
    >
      <FileText size={16} className="shrink-0 text-danger" aria-hidden="true" />
      <span className="truncate">{file.emri}</span>
      <span className="sr-only">{t('chat.openFile')}</span>
    </button>
  )
}

export function Message({ message, me, members, isDirector, highlighted, onEdit, onDelete, onPin, now, first = true }) {
  const { t } = useTranslation()
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState('')
  const author = members.find((m) => m.id === message.autori.id) ?? message.autori
  const mine = message.autori.id === me.id
  const changeable = canChange(message, me.id, now)

  async function save() {
    if (await onEdit(message, draft)) setEditing(false)
  }

  const actions = !message.fshire && !editing && (
    <span className="flex shrink-0 items-center self-center opacity-100 sm:opacity-0 sm:group-focus-within:opacity-100 sm:group-hover:opacity-100">
      {changeable && message.teksti !== null && (
        <IconButton label={t('chat.edit')} onClick={() => { setDraft(message.teksti ?? ''); setEditing(true) }} data-testid="edit-message">
          <Pencil size={14} />
        </IconButton>
      )}
      {changeable && (
        <IconButton label={t('chat.delete')} onClick={() => onDelete(message)} data-testid="delete-message">
          <Trash2 size={14} />
        </IconButton>
      )}
      {isDirector && (
        <IconButton label={message.ngulur ? t('chat.unpin') : t('chat.pin')} onClick={() => onPin(message, !message.ngulur)} data-testid="pin-message">
          {message.ngulur ? <PinOff size={14} /> : <Pin size={14} />}
        </IconButton>
      )}
    </span>
  )

  return (
    <div
      id={`mesazh-${message.id}`}
      data-testid="chat-message"
      data-id={message.id}
      data-mine={mine || undefined}
      data-first={first || undefined}
      className={`group flex items-end gap-2 px-2 ${first ? 'mt-3' : 'mt-0.5'} ${mine ? 'flex-row-reverse' : ''}`}
    >
      {mine ? null : first ? <Avatar person={author} size="h-8 w-8" /> : <span className="w-8 shrink-0" aria-hidden="true" />}
      <div className={`flex max-w-[min(78%,640px)] min-w-0 flex-col gap-0.5 ${mine ? 'items-end' : 'items-start'}`}>
        {first && (
          <div className={`flex flex-wrap items-center gap-x-2 gap-y-0.5 px-1 ${mine ? 'flex-row-reverse' : ''}`}>
            <span className="text-meta font-semibold text-ink">{mine ? t('chat.you') : fullName(author)}</span>
            {author.role === 'drejtor' && <Pill tone="teal">{t('roles.drejtor')}</Pill>}
            {author.ne_pushim && <Pill tone="amber">{t('chat.onLeave')}</Pill>}
          </div>
        )}
        <div className={`flex items-center gap-1 ${mine ? 'flex-row-reverse' : ''}`}>
        <div
          className={`min-w-0 rounded-2xl px-3 py-2 transition-shadow ${mine ? 'rounded-br-md bg-primary-tint' : 'rounded-bl-md border border-line bg-sunken'} ${highlighted ? 'ring-2 ring-warning' : ''}`}
          data-testid="chat-bubble"
        >
        {message.fshire ? (
          <p className="text-body text-ink-2 italic" data-testid="deleted">{t('chat.deleted')}</p>
        ) : editing ? (
          <div className="flex flex-col gap-2">
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); save() }
                if (e.key === 'Escape') setEditing(false)
              }}
              rows={2}
              autoFocus
              className="w-full resize-y rounded-sm border border-line-strong px-3 py-2 text-body text-ink focus:border-primary focus:outline-none"
              data-testid="edit-text"
            />
            <div className="flex gap-2">
              <Button size="sm" onClick={save} data-testid="save-edit">{t('chat.save')}</Button>
              <Button size="sm" variant="secondary" onClick={() => setEditing(false)}>{t('common.cancel')}</Button>
            </div>
          </div>
        ) : (
          <>
            {message.teksti && <MessageText message={message} members={members} />}
            {message.skedari && <Attachment file={message.skedari} />}
          </>
        )}
        <span className={`mt-0.5 flex items-center gap-1.5 text-caption text-ink-2 ${mine ? 'justify-end' : ''}`}>
          {message.ngulur && <Pin size={11} className="text-primary" aria-label={t('chat.pinned')} />}
          {message.ndryshuar && <span data-testid="edited">({t('chat.edited')})</span>}
          <time dateTime={message.created_at} title={dateTime(message.created_at)}>{clock(message.created_at)}</time>
        </span>
        </div>
        {actions}
        </div>
      </div>
    </div>
  )
}

export function Composer({ members, me, maxMb, onSend, sending, resendRef, onTyping }) {
  const { t } = useTranslation()
  const [text, setText] = useState('')
  const [file, setFile] = useState(null)
  const [chosen, setChosen] = useState([])
  const [mention, setMention] = useState(null)
  const [active, setActive] = useState(0)
  const area = useRef(null)
  const picker = useRef(null)
  const choices = mention ? mentionChoices(members, mention.query, me.id) : []

  function track(value, caret) {
    if (value.trim()) onTyping?.()
    setText(value)
    setMention(mentionAt(value, caret))
    setActive(0)
  }

  function pick(person) {
    const caret = area.current?.selectionStart ?? text.length
    const next = applyMention(text, caret, mention, person)
    setText(next.text)
    setChosen((list) => (list.some((p) => p.id === person.id) ? list : [...list, person]))
    setMention(null)
    requestAnimationFrame(() => {
      area.current?.focus()
      area.current?.setSelectionRange(next.caret, next.caret)
    })
  }

  async function send() {
    if (sending || (!text.trim() && !file)) return
    if (await onSend(text, chosen, file)) {
      setText('')
      setFile(null)
      setChosen([])
      setMention(null)
      if (picker.current) picker.current.value = ''
    }
  }

  // "Provo përsëri" above the chat sends what is still here (a failed send keeps the text and the file)
  useEffect(() => {
    if (resendRef) resendRef.current = send
  })

  function onKeyDown(event) {
    if (choices.length > 0) {
      if (event.key === 'ArrowDown') { event.preventDefault(); setActive((i) => (i + 1) % choices.length); return }
      if (event.key === 'ArrowUp') { event.preventDefault(); setActive((i) => (i - 1 + choices.length) % choices.length); return }
      if (event.key === 'Enter' || event.key === 'Tab') { event.preventDefault(); pick(choices[active]); return }
      if (event.key === 'Escape') { setMention(null); return }
    }
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      send()
    }
  }

  return (
    <div className="relative shrink-0 border-t border-line bg-surface px-3 py-3 sm:px-4">
      {choices.length > 0 && (
        <ul role="listbox" className="absolute bottom-full left-3 z-10 mb-1 w-72 max-w-[calc(100%-24px)] overflow-hidden rounded-item border border-line bg-surface shadow-card" data-testid="mention-list">
          {choices.map((person, index) => (
            <li key={person.id} role="option" aria-selected={index === active}>
              <button
                type="button"
                onMouseDown={(e) => { e.preventDefault(); pick(person) }}
                className={`flex w-full items-center gap-2.5 px-3 py-2 text-left text-meta ${index === active ? 'bg-primary-tint text-primary' : 'text-ink hover:bg-sunken'}`}
              >
                <Avatar person={person} size="h-7 w-7" />
                <span className="flex-1 truncate font-semibold">{fullName(person)}</span>
                <span className="text-caption text-ink-2">{t(`roles.${person.role}`)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {file && (
        <div className="mb-2 inline-flex max-w-full items-center gap-2 rounded-pill bg-sunken px-3 py-1 text-meta text-ink" data-testid="chosen-file">
          <Paperclip size={13} aria-hidden="true" />
          <span className="truncate">{file.name}</span>
          <button type="button" onClick={() => { setFile(null); if (picker.current) picker.current.value = '' }} aria-label={t('chat.removeFile')} className="text-ink-2 hover:text-ink">
            <X size={13} />
          </button>
        </div>
      )}
      <div className="flex items-end gap-2">
        <IconButton label={t('chat.attach', { mb: maxMb })} onClick={() => picker.current?.click()} className="mb-1" data-testid="attach">
          <Paperclip size={18} />
        </IconButton>
        <input
          ref={picker}
          type="file"
          accept=".jpg,.jpeg,.png,.pdf,image/jpeg,image/png,application/pdf"
          className="hidden"
          data-testid="file-input"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
        <textarea
          ref={area}
          value={text}
          onChange={(e) => track(e.target.value, e.target.selectionStart)}
          onKeyDown={onKeyDown}
          onClick={(e) => setMention(mentionAt(text, e.target.selectionStart))}
          onBlur={() => setTimeout(() => setMention(null), 150)}
          rows={1}
          placeholder={t('chat.placeholder')}
          aria-label={t('chat.placeholder')}
          className="max-h-40 min-h-[42px] flex-1 resize-none rounded-btn border border-line-strong px-3 py-2.5 text-body text-ink [field-sizing:content] focus:border-primary focus:outline-none"
          data-testid="composer"
        />
        <Button onClick={send} disabled={sending || (!text.trim() && !file)} aria-label={t('chat.send')} data-testid="send">
          <SendHorizontal size={16} aria-hidden="true" />
          <span className="hidden sm:inline">{t('chat.send')}</span>
        </Button>
      </div>
      <p className="mt-1.5 hidden text-caption text-ink-2 sm:block">{t('chat.hint')}</p>
    </div>
  )
}

export function Members({ members, onClose }) {
  const { t } = useTranslation()
  return (
    <div className="flex h-full flex-col" data-testid="chat-members">
      <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
        <span className="text-meta font-semibold text-ink">{t('chat.members', { count: members.length })}</span>
        {onClose && (
          <IconButton label={t('common.close')} onClick={onClose} align="end">
            <X size={16} />
          </IconButton>
        )}
      </div>
      <ul tabIndex={0} aria-label={t('chat.members', { count: members.length })}
        className="flex flex-1 flex-col gap-0.5 overflow-y-auto p-2 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary">
        {members.map((person) => (
          <li key={person.id} className="flex items-center gap-2.5 rounded-sm px-2 py-2" data-testid="member" data-id={person.id}>
            <Avatar person={person} online={person.online} size="h-8 w-8" />
            <span className="flex min-w-0 flex-1 flex-col">
              <span className="truncate text-meta font-semibold text-ink">{fullName(person)}</span>
              <span className="text-caption text-ink-2">{t(`roles.${person.role}`)}</span>
            </span>
            {person.ne_pushim && <Pill tone="amber"><span data-testid="leave-badge">{t('chat.onLeave')}</span></Pill>}
          </li>
        ))}
      </ul>
    </div>
  )
}

/** The pinned announcements (STEP 34: compact): one line with the newest, a chevron opens all of
    them in full. A click on one shows it in the list. */
export function PinnedBar({ pinned, isDirector, onUnpin, onJump }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  if (pinned.length === 0) return null
  const shown = open ? pinned : pinned.slice(0, 1)
  return (
    <div className="shrink-0 border-b border-line bg-primary-tint/40 px-3 py-1.5 sm:px-4" data-testid="pinned" data-open={open}>
      <div className="flex items-start gap-2">
        <Pin size={14} className="mt-[3px] shrink-0 text-primary" aria-label={t('chat.announcements')} />
        <ul className={`flex min-w-0 flex-1 flex-col ${open ? 'gap-1.5 py-0.5' : ''}`}>
          {shown.map((message) => (
            <li key={message.id} className="flex min-w-0 items-start gap-2" data-testid="pinned-item">
              <button type="button" onClick={() => onJump(message.id)} className="min-w-0 flex-1 text-left">
                {open ? (
                  <>
                    <span className="block text-caption font-semibold text-ink-2">{fullName(message.autori)} · {dateTime(message.created_at)}</span>
                    <span className="block text-meta whitespace-pre-line text-ink">{message.teksti || message.skedari?.emri}</span>
                  </>
                ) : (
                  <span className="block truncate text-meta text-ink">
                    <span className="font-semibold text-ink-2">{fullName(message.autori)}: </span>
                    {message.teksti || message.skedari?.emri}
                  </span>
                )}
              </button>
              {isDirector && (
                <IconButton label={t('chat.unpin')} onClick={() => onUnpin(message)} className="-my-1">
                  <PinOff size={14} />
                </IconButton>
              )}
            </li>
          ))}
        </ul>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          className="flex shrink-0 items-center gap-1 rounded-sm text-caption font-semibold text-primary hover:underline"
          data-testid="pinned-toggle"
        >
          {pinned.length > 1 && !open && <span>{t('chat.showAll', { count: pinned.length })}</span>}
          {open && <span className="max-sm:sr-only">{t('chat.showLess')}</span>}
          {open ? <ChevronUp size={15} aria-hidden="true" /> : <ChevronDown size={15} aria-hidden="true" />}
          {pinned.length === 1 && !open && <span className="sr-only">{t('chat.showAll', { count: 1 })}</span>}
        </button>
      </div>
    </div>
  )
}

export function SearchPanel({ onJump, onClose }) {
  const { t } = useTranslation()
  const [query, setQuery] = useState('')
  const [results, setResults] = useState(null)

  const searching = query.trim().length >= 2
  useEffect(() => {
    if (query.trim().length < 2) return undefined
    const timer = setTimeout(() => {
      api.get('/biseda/kerko', { params: { q: query.trim() } }).then(({ data }) => setResults(data)).catch(() => setResults([]))
    }, 250)
    return () => clearTimeout(timer)
  }, [query])

  return (
    <div className="border-b border-line bg-surface px-3 py-3 sm:px-4" data-testid="chat-search">
      <div className="flex items-center gap-2">
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t('chat.searchPlaceholder')}
          aria-label={t('chat.search')}
          autoFocus
          className="h-10 flex-1 rounded-btn border border-line-strong px-3 text-body text-ink focus:border-primary focus:outline-none"
          data-testid="search-input"
        />
        <IconButton label={t('common.close')} onClick={onClose} align="end">
          <X size={16} />
        </IconButton>
      </div>
      {searching && results && (
        <ul className="mt-2 flex max-h-64 flex-col gap-1 overflow-y-auto">
          {results.length === 0 && <li className="px-2 py-1.5 text-meta text-ink-2">{t('chat.noResults')}</li>}
          {results.map((message) => (
            <li key={message.id}>
              <button type="button" onClick={() => onJump(message.id)} className="w-full rounded-sm px-2 py-1.5 text-left hover:bg-sunken" data-testid="search-result">
                <span className="text-caption font-semibold text-ink-2">{fullName(message.autori)} · {dateTime(message.created_at)}</span>
                <span className="line-clamp-2 block text-meta text-ink">{message.teksti || message.skedari?.emri}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
