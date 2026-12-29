import { Search, X } from 'lucide-react'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { searchSender } from '../utils/search'

/* The search field (STEP 39): a magnifier, the text, × to clear. The typed text shows at once; onSearch is
   called once the typing pauses (`delay` ms), so a list is asked for once per pause, not per key. The value
   comes from outside (the URL's ?q=) and follows it when it changes there (back / forward). Escape clears.
   STEP 42: the pause ends in the newest onSearch (searchSender), so a tab clicked meanwhile is kept. */

export default function SearchBox({ value, onSearch, placeholder, label, delay = 300, testid = 'kerko', className = '', children, ...props }) {
  const { t } = useTranslation()
  const [text, setText] = useState(value ?? '')
  const sent = useRef(value ?? '')
  const sender = useRef(null)
  if (sender.current === null) sender.current = searchSender(delay, onSearch)
  // every render's onSearch: it knows the URL as it is now (a tab clicked during the pause included)
  useLayoutEffect(() => {
    sender.current.update((next) => {
      sent.current = next
      onSearch(next)
    })
  })

  // the URL changed by itself (back / forward, a link): show what it says
  useEffect(() => {
    if ((value ?? '') !== sent.current) {
      sent.current = value ?? ''
      setText(value ?? '')
    }
  }, [value])

  useEffect(() => () => sender.current.cancel(), [])

  function send(next) {
    sender.current.send(next)
  }

  function change(next) {
    setText(next)
    sender.current.change(next)
  }

  function clear() {
    setText('')
    send('')
  }

  return (
    <div className={`relative ${className}`} data-testid={`${testid}-box`}>
      <Search size={16} aria-hidden className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-ink-3" />
      <input
        type="search"
        value={text}
        onChange={(event) => change(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === 'Escape' && text) {
            event.preventDefault()
            clear()
          } else if (event.key === 'Enter') {
            send(text)
          }
        }}
        placeholder={placeholder}
        aria-label={label || placeholder}
        maxLength={200}
        data-testid={testid}
        className="w-full rounded-btn border border-line bg-surface py-2.5 pr-10 pl-9 text-body text-ink outline-none placeholder:text-ink-3 focus:border-primary focus:ring-[3px] focus:ring-primary/15 [&::-webkit-search-cancel-button]:hidden"
        {...props}
      />
      {text && (
        <button
          type="button"
          onClick={clear}
          aria-label={t('search.clear')}
          title={t('search.clear')}
          data-testid={`${testid}-pastro`}
          className="absolute top-1/2 right-1.5 -translate-y-1/2 rounded-sm p-1.5 text-ink-2 hover:bg-neutral-tint hover:text-ink"
        >
          <X size={16} />
        </button>
      )}
      {children}
    </div>
  )
}
