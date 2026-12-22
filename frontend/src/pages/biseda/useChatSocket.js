import { useEffect, useRef, useState } from 'react'
import { API_URL, refreshAccessToken, tokens } from '../../api/client'

/* The chat's real-time link (STEP 31): a WebSocket to /biseda/ws. If it drops it reconnects (1 s,
   2 s, … up to 30 s); while it is down the page polls (`connected` is false). Close 4401 = the
   access token expired: refreshed, then connected again. Close 4403 = no longer in the group:
   it stops (the page's next request ends the session). */

const PING_MS = 25000
const MAX_DELAY_MS = 30000

export function socketUrl(base, token) {
  const url = new URL('/biseda/ws', base)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  url.searchParams.set('token', token ?? '')
  return url.toString()
}

export default function useChatSocket(onEvent) {
  const [connected, setConnected] = useState(false)
  const handler = useRef(onEvent)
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
      socket = new WebSocket(socketUrl(API_URL, token))
      socket.onopen = () => {
        attempt = 0
        setConnected(true)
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
        setConnected(false)
        if (stopped || event.code === 4403) return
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

    connect()
    return () => {
      stopped = true
      clearTimeout(retry)
      clearInterval(ping)
      socket?.close()
    }
  }, [])

  return connected
}
