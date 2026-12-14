import { CheckCircle2, X } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

/* STEP 27: success messages as toasts (bottom right). They hide after a few seconds and can be
   closed; they wait while the pointer is on their × or the keyboard focus is in them. A toast
   never blocks the page: clicks go through it to the button under it (only the × is clickable).
   Errors stay inline, next to their form. */

const DURATION = 5000
const ToastContext = createContext(() => {})

function ToastItem({ toast, onClose }) {
  const { t } = useTranslation()
  const [paused, setPaused] = useState(false)
  const left = useRef(DURATION)
  const started = useRef(0)

  useEffect(() => {
    if (paused) return undefined
    started.current = Date.now()
    const timer = setTimeout(() => onClose(toast.id), left.current)
    return () => {
      clearTimeout(timer)
      left.current -= Date.now() - started.current
    }
  }, [paused, onClose, toast.id])

  return (
    <div
      role="status"
      data-testid="toast"
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
      className="pointer-events-none flex w-full items-start gap-2.5 rounded-item border border-success/30 bg-white px-4 py-3 shadow-xl"
    >
      <CheckCircle2 size={18} className="mt-px shrink-0 text-success" aria-hidden="true" />
      <span className="flex-1 text-meta leading-[18px] font-semibold text-ink">{toast.message}</span>
      <button
        type="button"
        onClick={() => onClose(toast.id)}
        onMouseEnter={() => setPaused(true)}
        onMouseLeave={() => setPaused(false)}
        aria-label={t('common.close')}
        title={t('common.close')}
        className="pointer-events-auto -my-0.5 rounded-sm p-0.5 text-ink-2 hover:text-ink"
      >
        <X size={15} />
      </button>
    </div>
  )
}

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const next = useRef(1)
  const close = useCallback((id) => setToasts((list) => list.filter((item) => item.id !== id)), [])
  const show = useCallback((message) => {
    if (!message) return
    const id = next.current++
    setToasts((list) => [...list.slice(-3), { id, message }])
  }, [])

  return (
    <ToastContext.Provider value={show}>
      {children}
      <div
        aria-live="polite"
        data-testid="toasts"
        className="pointer-events-none fixed right-4 bottom-4 left-4 z-50 flex flex-col items-end gap-2 sm:left-auto sm:w-[380px]"
      >
        {toasts.map((toast) => (
          <ToastItem key={toast.id} toast={toast} onClose={close} />
        ))}
      </div>
    </ToastContext.Provider>
  )
}

/** toast('…') shows a success message. */
// eslint-disable-next-line react-refresh/only-export-components
export function useToast() {
  return useContext(ToastContext)
}
