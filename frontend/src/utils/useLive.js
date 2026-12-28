import { useEffect } from 'react'

/** Reload a page's data while it is on screen (STEP 39/40): every `ms`, and at once when the tab comes back
    into view or the window regains focus, so another user's change (an assignment, an approval) shows
    without a reload. Nothing runs while the tab is hidden. */
export default function useLive(reload, ms = 5000) {
  useEffect(() => {
    const again = () => {
      if (document.visibilityState === 'visible') reload()
    }
    const timer = setInterval(again, ms)
    window.addEventListener('focus', again)
    document.addEventListener('visibilitychange', again)
    return () => {
      clearInterval(timer)
      window.removeEventListener('focus', again)
      document.removeEventListener('visibilitychange', again)
    }
  }, [reload, ms])
}
