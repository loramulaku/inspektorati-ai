import { Check, Scale, Search, Sparkles } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import { Alert, Button, Loading, Pill } from '../../components/ui'
import { subcategoryLabel } from '../../labels'
import { articleChanges, articleReasons } from './work'

/* "Gjej nenin" (STEP 40): the legal articles closest to the request (the local RAG search, asked with the AI's
   formal summary when there is one, in the request's subcategory first), each with a short "why"; the
   inspector ticks the ones that apply and saves the choice (POST / DELETE /kerkesa/{id}/nenet/{nr}). The
   articles already confirmed come ticked. Read-only once the procesverbal is confirmed. */

export default function NenetDialog({ kerkesaId, onClose, onSaved }) {
  const { t } = useTranslation()
  const [data, setData] = useState(null)
  const [picked, setPicked] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let alive = true
    api
      .get(`/kerkesa/${kerkesaId}/nenet`, { params: { k: 6 } })
      .then(({ data: found }) => {
        if (!alive) return
        setData(found)
        setPicked(new Set(found.konfirmuara.map((a) => a.nr_katalogut)))
      })
      .catch((err) => alive && setError(errorMessage(err)))
    return () => {
      alive = false
    }
  }, [kerkesaId])

  useEffect(() => {
    const onKey = (event) => event.key === 'Escape' && !busy && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [busy, onClose])

  // the confirmed articles the search did not bring back still show (ticked), first
  const rows = useMemo(() => {
    if (!data) return []
    const found = new Set(data.rezultatet.map((r) => r.nr))
    const extra = data.konfirmuara.filter((a) => !found.has(a.nr_katalogut)).map((a) => ({ nr: a.nr_katalogut, neni: a.neni, shkelja: a.shkelja ?? '', confirmedOnly: true }))
    return [...extra, ...data.rezultatet]
  }, [data])

  const readOnly = data && (!data.mund_te_konfirmoje || data.bllokuar)
  const changes = data && picked ? articleChanges(data.konfirmuara.map((a) => a.nr_katalogut), picked) : { add: [], remove: [] }
  const dirty = changes.add.length + changes.remove.length > 0

  function toggle(nr) {
    setPicked((current) => {
      const next = new Set(current)
      if (next.has(nr)) next.delete(nr)
      else next.add(nr)
      return next
    })
  }

  async function save() {
    setBusy(true)
    setError('')
    try {
      let saved = null
      for (const nr of changes.add) saved = (await api.post(`/kerkesa/${kerkesaId}/nenet/${nr}`)).data
      for (const nr of changes.remove) saved = (await api.delete(`/kerkesa/${kerkesaId}/nenet/${nr}`)).data
      onSaved?.(saved?.konfirmuara ?? data.konfirmuara)
      onClose()
    } catch (err) {
      setError(errorMessage(err))
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-ink/40 px-4" onMouseDown={() => !busy && onClose()}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={t('work.articles.title')}
        data-testid="gjej-nenin-dialog"
        data-loaded={data ? 'true' : 'false'}
        onMouseDown={(event) => event.stopPropagation()}
        className="flex max-h-[88vh] w-full max-w-[680px] flex-col gap-3 rounded-card border border-line bg-surface px-5 py-[18px] shadow-xl"
      >
        <div className="flex items-start gap-2.5">
          <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary-tint text-primary">
            <Scale size={16} aria-hidden="true" />
          </span>
          <div className="flex min-w-0 flex-col gap-0.5">
            <h2 className="text-card-title font-bold text-ink">
              {t('work.articles.title')}
              {data ? ` · ${data.numri_gjurmimit}` : ''}
            </h2>
            {data && (
              <p className="text-meta text-ink-2" data-testid="nenet-burimi">
                <Sparkles size={13} className="mr-1 inline text-primary" aria-hidden="true" />
                {data.burimi_i_pyetjes === 'permbledhja_ai' ? t('work.articles.fromAi') : t('work.articles.fromText')}
                {data.fusha ? ` · ${t('work.articles.inSubcategory', { name: subcategoryLabel(t, data.fusha) })}` : ` · ${t('work.articles.wholeCatalog')}`}
              </p>
            )}
          </div>
        </div>
        {error && <Alert>{error}</Alert>}
        {!data && !error && <Loading />}
        {readOnly && <Alert tone="amber">{data.bllokuar ? t('work.articles.locked') : t('work.articles.readOnly')}</Alert>}
        {data && (
          <ul className="-mx-1 flex min-h-0 flex-col gap-2 overflow-auto px-1" data-testid="nenet-lista">
            {rows.length === 0 && <li className="text-meta text-ink-2">{t('work.articles.none')}</li>}
            {rows.map((row) => {
              const on = picked?.has(row.nr)
              return (
                <li key={row.nr}>
                  <label
                    className={`flex cursor-pointer gap-3 rounded-item border px-3.5 py-3 ${on ? 'border-primary bg-primary-tint/50' : 'border-line hover:bg-sunken'} ${readOnly ? 'cursor-default' : ''}`}
                    data-testid="neni-propozuar"
                    data-nr={row.nr}
                    data-checked={on ? 'true' : 'false'}
                  >
                    <input type="checkbox" className="mt-1 h-4 w-4 shrink-0 accent-[var(--color-primary)]" checked={Boolean(on)} disabled={readOnly || busy} onChange={() => toggle(row.nr)} data-testid="neni-zgjidh" />
                    <span className="flex min-w-0 flex-1 flex-col gap-1">
                      <span className="flex flex-wrap items-center gap-2">
                        <span className="text-body font-semibold text-ink">{row.neni}</span>
                        {row.confirmedOnly && <Pill tone="teal">{t('work.articles.confirmed')}</Pill>}
                        {row.perputhje_e_dobet && <Pill tone="amber">{t('work.articles.weak')}</Pill>}
                        {row.ngjashmeria !== undefined && <span className="text-caption font-semibold text-ink-2">{Math.round(row.ngjashmeria * 100)}%</span>}
                      </span>
                      {row.shkelja && <span className="text-meta text-ink">{row.shkelja}</span>}
                      <span className="text-caption text-ink-2" data-testid="neni-arsyeja">
                        {articleReasons(t, row, data).join(' · ')}
                      </span>
                    </span>
                  </label>
                </li>
              )
            })}
          </ul>
        )}
        <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3">
          <Link to={`/baza-ligjore?kerkesa=${kerkesaId}`} className="inline-flex items-center gap-1.5 text-meta font-semibold text-primary hover:underline" data-testid="kerko-vete">
            <Search size={14} aria-hidden="true" />
            {t('work.articles.searchMyself')}
          </Link>
          <div className="flex-1" />
          <Button variant="secondary" onClick={onClose} disabled={busy} data-testid="nenet-mbyll">
            {readOnly ? t('common.close') : t('common.cancel')}
          </Button>
          {!readOnly && (
            <Button onClick={save} disabled={!data || !dirty || busy} data-testid="nenet-ruaj">
              <Check size={15} aria-hidden="true" />
              {busy ? t('common.saving') : t('work.articles.save', { count: picked?.size ?? 0 })}
            </Button>
          )}
        </div>
      </div>
    </div>
  )
}
