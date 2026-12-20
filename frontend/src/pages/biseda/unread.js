import { useEffect, useSyncExternalStore } from 'react'
import { api } from '../../api/client'

/* The unread count of "Biseda e ekipit" for the sidebar badge (STEP 31): GET /biseda/statusi every
   30 s while a page shows the badge, and at once when the chat reports a new number. */

const EVERY_MS = 30000
let count = 0
const listeners = new Set()

function emit(value) {
  if (value === count) return
  count = value
  listeners.forEach((listener) => listener())
}

export function setUnread(value) {
  emit(Math.max(0, Number(value) || 0))
}

export function refreshUnread() {
  return api
    .get('/biseda/statusi')
    .then(({ data }) => setUnread(data.pa_lexuar))
    .catch(() => {}) // the badge is a hint: a failed check leaves the last number
}

function subscribe(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

/** The current unread count; `poll`: keep it fresh (the sidebar). */
export function useUnread(poll = false) {
  useEffect(() => {
    if (!poll) return undefined
    refreshUnread()
    const timer = setInterval(refreshUnread, EVERY_MS)
    return () => clearInterval(timer)
  }, [poll])
  return useSyncExternalStore(subscribe, () => count)
}
