import { ChevronLeft, ChevronRight, Download, FileText, ImageOff, Images } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { Alert, Button, Card, IconButton, Modal } from '../../components/ui'
import { downloadFile, openFile } from '../../utils/download'
import { fileSize, galleryStep } from './files'

/* STEP 42: the files the citizen sent with the request — before, the page only said "4 skedarë" (and counted the
   procesverbal's PDF among them), so the inspector never saw the photos. Now: the photos as a gallery of
   thumbnails (GET /attachments/{id}/miniatura), a click opens the full photo (← → between them, Esc closes) with
   "Shkarko"; a PDF has "Hap" and "Shkarko". The files are protected (the citizen's personal data): each is fetched
   with the token and shown from memory, never through a public link. */

/** A protected image as an object URL (null while loading, '' if it failed); freed when no longer shown. */
function useProtectedImage(path) {
  const [state, setState] = useState({ path: null, url: null })
  useEffect(() => {
    let alive = true
    let url = null
    api
      .get(path, { responseType: 'blob' })
      .then((response) => {
        url = URL.createObjectURL(response.data)
        if (alive) setState({ path, url })
        else URL.revokeObjectURL(url)
      })
      .catch(() => alive && setState({ path, url: '' }))
    return () => {
      alive = false
      if (url) URL.revokeObjectURL(url)
    }
  }, [path])
  return state.path === path ? state.url : null
}

function Thumbnail({ file, onOpen }) {
  const { t } = useTranslation()
  const url = useProtectedImage(`/attachments/${file.id}/miniatura`)
  return (
    <li>
      <button
        type="button"
        onClick={onOpen}
        aria-label={t('attachments.openPhoto', { name: file.emri })}
        title={file.emri}
        className="group relative block aspect-[4/3] w-full overflow-hidden rounded-item border border-line bg-sunken focus-visible:ring-[3px] focus-visible:ring-primary/40 focus-visible:outline-none"
        data-testid="foto-miniature"
        data-id={file.id}
      >
        {url ? (
          <img src={url} alt="" className="h-full w-full object-cover transition-transform duration-200 group-hover:scale-[1.03]" data-testid="foto-img" />
        ) : (
          <span className="flex h-full w-full items-center justify-center text-ink-2">
            {url === '' ? <ImageOff size={22} aria-hidden="true" /> : <span className="h-5 w-5 animate-spin rounded-full border-2 border-line border-t-primary" aria-hidden="true" />}
          </span>
        )}
        <span className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/60 to-transparent px-2 pt-4 pb-1 text-left text-caption font-semibold text-white">
          {file.emri}
        </span>
      </button>
    </li>
  )
}

function Viewer({ photos, index, onMove, onClose }) {
  const { t } = useTranslation()
  const file = photos[index]
  const url = useProtectedImage(`/attachments/${file.id}/download`)
  const [error, setError] = useState('')
  const step = useCallback((by) => onMove(galleryStep(index, by, photos.length)), [index, onMove, photos.length])
  const several = photos.length > 1

  function download() {
    setError('')
    downloadFile(`/attachments/${file.id}/download`, file.emri).catch((err) => setError(errorMessage(err)))
  }

  return (
    <Modal
      title={t('attachments.viewerTitle', { name: file.emri, n: index + 1, total: photos.length })}
      onClose={onClose}
      testid="foto-shikuesi"
      width="max-w-[min(1100px,calc(100vw-32px))]"
    >
      <div
        className="flex flex-col gap-3"
        onKeyDown={(event) => {
          if (event.key === 'ArrowRight') step(1)
          if (event.key === 'ArrowLeft') step(-1)
        }}
      >
        {error && <Alert>{error}</Alert>}
        <div className="relative flex min-h-[240px] items-center justify-center rounded-item bg-ink/90" data-testid="foto-e-plote" data-id={file.id}>
          {url ? (
            <img src={url} alt={file.emri} className="max-h-[calc(100dvh-220px)] max-w-full object-contain" data-testid="foto-e-plote-img" />
          ) : (
            <span className="h-6 w-6 animate-spin rounded-full border-2 border-white/30 border-t-white" role="status" aria-label={t('common.loading')} />
          )}
          {several && (
            <>
              <button type="button" onClick={() => step(-1)} aria-label={t('attachments.previous')} title={t('attachments.previous')}
                className="absolute top-1/2 left-2 -translate-y-1/2 rounded-full bg-white/90 p-2 text-ink shadow hover:bg-white focus-visible:ring-[3px] focus-visible:ring-white/60 focus-visible:outline-none" data-testid="foto-para">
                <ChevronLeft size={20} />
              </button>
              <button type="button" onClick={() => step(1)} aria-label={t('attachments.next')} title={t('attachments.next')}
                className="absolute top-1/2 right-2 -translate-y-1/2 rounded-full bg-white/90 p-2 text-ink shadow hover:bg-white focus-visible:ring-[3px] focus-visible:ring-white/60 focus-visible:outline-none" data-testid="foto-pas">
                <ChevronRight size={20} />
              </button>
            </>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-meta text-ink-2" data-testid="foto-numri">
            {t('attachments.counter', { n: index + 1, total: photos.length })}
            {file.madhesia ? ` · ${fileSize(file.madhesia)}` : ''}
          </span>
          <div className="flex-1" />
          <Button size="sm" variant="outline" onClick={download} data-testid="shkarko-foton">
            <Download size={15} aria-hidden="true" />
            {t('attachments.download')}
          </Button>
          <Button size="sm" variant="secondary" onClick={onClose}>
            {t('common.close')}
          </Button>
        </div>
      </div>
    </Modal>
  )
}

export default function Bashkangjitjet({ files }) {
  const { t } = useTranslation()
  const [viewing, setViewing] = useState(null) // index in photos
  const [error, setError] = useState('')
  const photos = files.filter((file) => file.lloji === 'foto')
  const documents = files.filter((file) => file.lloji !== 'foto')

  const run = (call) => {
    setError('')
    call().catch((err) => setError(errorMessage(err)))
  }

  return (
    <Card data-testid="bashkangjitjet" aria-labelledby="bashkangjitjet-titulli">
      <div className="flex items-center gap-2">
        <Images size={18} className="text-primary" aria-hidden="true" />
        <h2 id="bashkangjitjet-titulli" className="text-card-title font-bold text-ink">
          {t('attachments.title')}
        </h2>
        <div className="flex-1" />
        <span className="text-meta text-ink-2" data-testid="bashkangjitjet-numri">
          {t('attachments.count', { count: files.length })}
        </span>
      </div>
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      {files.length === 0 && <p className="text-meta text-ink-2">{t('attachments.none')}</p>}
      {photos.length > 0 && (
        <ul className="grid grid-cols-2 gap-2.5 sm:grid-cols-3" data-testid="galeria" aria-label={t('attachments.photos')}>
          {photos.map((file, index) => (
            <Thumbnail key={file.id} file={file} onOpen={() => setViewing(index)} />
          ))}
        </ul>
      )}
      {documents.length > 0 && (
        <ul className="flex flex-col gap-2" data-testid="dokumentet">
          {documents.map((file) => (
            <li key={file.id} className="flex items-center gap-3 rounded-item border border-line px-3 py-2" data-testid="dokument" data-id={file.id}>
              <FileText size={18} className="shrink-0 text-primary" aria-hidden="true" />
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="truncate text-meta font-semibold text-ink">{file.emri}</span>
                {file.madhesia ? <span className="text-caption text-ink-2">{fileSize(file.madhesia)}</span> : null}
              </span>
              <Button size="sm" variant="secondary" onClick={() => run(() => openFile(`/attachments/${file.id}/download`))} data-testid="hap-dokumentin">
                {t('attachments.open')}
              </Button>
              <IconButton label={t('attachments.downloadName', { name: file.emri })} onClick={() => run(() => downloadFile(`/attachments/${file.id}/download`, file.emri))} align="end" data-testid="shkarko-dokumentin">
                <Download size={16} />
              </IconButton>
            </li>
          ))}
        </ul>
      )}
      {viewing !== null && photos[viewing] && (
        <Viewer photos={photos} index={viewing} onMove={setViewing} onClose={() => setViewing(null)} />
      )}
    </Card>
  )
}
