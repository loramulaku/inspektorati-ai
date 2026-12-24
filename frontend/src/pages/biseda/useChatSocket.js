import { useCallback, useEffect, useRef, useState } from 'react'
import { API_URL, refreshAccessToken, tokens } from '../../api/client'

/* The chat's real-time link (STEP 31): a WebSocket to /biseda/ws. If it drops it reconnects (1 s,
   2 s, … up to 30 s); while it is down the page polls (`connected` is false). Close 4401 = the
   access token expired: refreshed, then connected again. Close 4403 = no longer in the group:
   it stops (the page's next request ends the session). Close 4408 = the page's address is not an
   allowed origin (STEP 36): it stops too.
   Returns { state, send }: the state is 'connecting' (the first attempt), 'live', 'reconnecting' (it
   dropped or could not connect, and tries again; the page shows "Po rilidhet…") or 'refused' (4403 /
   4408); send(text) sends on the open socket ("shkruan" while the user types, STEP 37), else nothing. */

const PING_MS = 25000
const MAX_DELAY_MS = 30000

export function socketUrl(base) {
  const url = new URL('/biseda/ws', base)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  return url.toString()
}

/** The token travels in the handshake's Sec-WebSocket-Protocol, never in the URL (STEP 37: a URL is
    written to the server's access log and the browser's console). */
export function socketProtocols(token) {
  return ['inspektorati', `bearer.${token ?? ''}`]
}

export const STOP_CODES = [4403, 4408]

export default function useChatSocket(onEvent) {
  const [state, setState] = useState('connecting')
  const handler = useRef(onEvent)
  const current = useRef(null)
  const send = useCallback((text) => {
    if (current.current?.readyState === WebSocket.OPEN) current.current.send(text)
  }, [])
  useEffect(() => {
    handler.current = onEvent
  })

  useEffect(() => {
    if (typeof WebSocket === 'undefined') return undefined
    let socket = null
    let stopped = false
    let attempt = 0
    let retry = null
    let ping = null

    function connect() {
      if (stopped) return
      const token = tokens.getAccess()
      socket = new WebSocket(socketUrl(API_URL), socketProtocols(token))
      current.current = socket
      socket.onopen = () => {
        attempt = 0
        setState('live')
        ping = setInterval(() => socket?.readyState === WebSocket.OPEN && socket.send('ping'), PING_MS)
      }
      socket.onmessage = (message) => {
        try {
          handler.current(JSON.parse(message.data))
        } catch {
          // not an event of ours
        }
      }
      socket.onclose = (event) => {
        clearInterval(ping)
        if (stopped) return
        if (STOP_CODES.includes(event.code)) {
          setState('refused')
          return
        }
        setState('reconnecting')
        if (event.code === 4401) {
          // the token this socket used: if the page already renewed it, no second refresh is sent
          refreshAccessToken(token).then(connect, () => {}) // a failed refresh ends the session elsewhere
          return
        }
        const delay = Math.min(MAX_DELAY_MS, 1000 * 2 ** attempt)
        attempt += 1
        retry = setTimeout(connect, delay)
      }
    }

    // one tick later: React's development double mount (mount, unmount, mount) then opens ONE socket
    // instead of opening one and closing it while it connects (the browser logs that as an error)
    retry = setTimeout(connect, 0)
    return () => {
      stopped = true
      clearTimeout(retry)
      clearInterval(ping)
      if (socket?.readyState === WebSocket.CONNECTING) {
        socket.onopen = () => socket.close() // closing a connecting socket is an error in the console
      } else {
        socket?.close()
      }
    }
  }, [])

  return { state, send }
}
