import { Printer, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { Alert, Button } from '../../components/ui'
import { viewerUrl } from './helpers'

/* The procesverbal PDF shown INSIDE the app (STEP 24): loaded through the API (the session's
   token), displayed in an embedded viewer without its toolbar, and printed with "Printo".
   No download action. */
export default function PdfShikuesi({ path, title, onClose }) {
  const { t } = useTranslation()
  const frameRef = useRef(null)
  const [url, setUrl] = useState('')
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let objectUrl = ''
    let cancelled = false
    api
      .get(path, { responseType: 'blob' })
      .then((response) => {
        objectUrl = URL.createObjectURL(new Blob([response.data], { type: 'application/pdf' }))
        if (cancelled) URL.revokeObjectURL(objectUrl)
        else setUrl(objectUrl)
      })
      .catch((err) => !cancelled && setError(errorMessage(err)))
    return () => {
      cancelled = true
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [path])

  useEffect(() => {
    const onKey = (event) => event.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  function print() {
    const frame = frameRef.current?.contentWindow
    if (!frame) return
    frame.focus()
    frame.print()
  }

  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-ink/50 px-4 py-6" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        data-testid="pdf-shikuesi"
        onMouseDown={(event) => event.stopPropagation()}
        className="flex h-full w-full max-w-[920px] flex-col gap-3 rounded-card border border-line bg-surface p-4 shadow-xl"
      >
        <div className="flex items-center gap-2">
          <h2 className="text-card-title font-bold text-ink">{title}</h2>
          <div className="flex-1" />
          <Button size="sm" onClick={print} disabled={!loaded} data-testid="printo">
            <Printer size={15} aria-hidden="true" />
            {t('procesverbal.print')}
          </Button>
          <button type="button" onClick={onClose} aria-label={t('common.close')} title={t('common.close')} className="rounded-sm p-1.5 text-ink-2 hover:bg-sunken" data-testid="mbyll-pdf">
            <X size={18} />
          </button>
        </div>
        {error && <Alert>{error}</Alert>}
        {!url && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}
        {url && (
          <iframe
            ref={frameRef}
            src={viewerUrl(url)}
            title={title}
            onLoad={() => setLoaded(true)}
            className="min-h-0 w-full flex-1 rounded-item border border-line"
            data-testid="pdf-korniza"
          />
        )}
      </div>
    </div>
  )
}
