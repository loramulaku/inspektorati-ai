import { AlertTriangle, ArrowLeft, CheckCircle2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { Alert, Button, EmptyState, Pill } from '../../components/ui'
import { dateTime } from '../../utils/date'
import { subcategoryLabel } from '../../labels'
import { toggleId } from '../procesverbal/helpers'
import { SEARCH_TIMEOUT_MS, formatMatch, searchError } from '../ligji/helpers'
import { confirmedNumbers, panelArticles, selectionChanged } from './nenet'
import { useToast } from '../../components/Toast'

/* "Nenet përkatëse" (STEP 24), opened from the request: the articles the local legal search
   SUGGESTS for this complaint, in detail (text, why suggested, similarity, weak-match warning).
   The inspector on the case team ticks the ones that fit and confirms them — the AI only
   suggests, the inspector decides. The confirmed ones (who + when) are the case's articles:
   the procesverbal shows them. The director reads; locked while the procesverbal is confirmed. */
export default function NenetPerkatese({ kerkesaId, onClose }) {
  const { t } = useTranslation()
  const [data, setData] = useState(null)
  const [selected, setSelected] = useState([])
  const [error, setError] = useState('')
  const toast = useToast()
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    // an answer of a superseded load (e.g. React's double effect in development, or a slow search)
    // must not arrive after the inspector started ticking and reset the selection
    let current = true
    api
      .get(`/kerkesa/${kerkesaId}/nenet`, { timeout: SEARCH_TIMEOUT_MS })
      .then((response) => {
        if (!current) return
        setData(response.data)
        setSelected(confirmedNumbers(response.data))
      })
      .catch((err) => current && setError(searchError(err)))
    return () => {
      current = false
    }
  }, [kerkesaId])

  useEffect(() => {
    const onKey = (event) => event.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  async function confirm() {
    setError('')
    setSaving(true)
    try {
      const { data: saved } = await api.put(`/kerkesa/${kerkesaId}/nenet/konfirmuara`, { nenet: selected })
      setData((current) => ({ ...current, konfirmuara: saved.konfirmuara }))
      setSelected(confirmedNumbers(saved))
      toast(t('articles.saved'))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  const editable = Boolean(data?.mund_te_konfirmoje)
  const why = data
    ? t('articles.why', {
        source: t(`legal.querySource.${data.burimi_i_pyetjes}`),
        scope: data.fusha ? subcategoryLabel(t, data.fusha) : t('legal.wholeCatalog'),
      })
    : ''

  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-ink/50 px-4 py-6" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={t('articles.title')}
        data-testid="nenet-perkatese"
        onMouseDown={(event) => event.stopPropagation()}
        className="flex max-h-full w-full max-w-[760px] flex-col gap-3 overflow-y-auto rounded-card border border-line bg-white p-5 shadow-xl"
      >
        <button
          type="button"
          onClick={onClose}
          className="inline-flex items-center gap-1.5 self-start rounded-sm text-meta font-semibold text-primary hover:underline focus-visible:ring-[3px] focus-visible:ring-primary/30 focus-visible:outline-none"
          data-testid="kthehu-te-kerkesa"
        >
          <ArrowLeft size={15} aria-hidden="true" />
          {t('articles.backToCase')}
        </button>
        <div className="flex items-center gap-2">
          <h2 className="text-card-title font-bold text-ink">{t('articles.title')}</h2>
          <div className="flex-1" />
          <button type="button" onClick={onClose} aria-label={t('common.close')} title={t('common.close')} className="rounded-sm p-1.5 text-ink-2 hover:bg-sunken">
            <X size={18} />
          </button>
        </div>
        <p className="text-caption text-ink-2">{t('legal.disclaimer')}</p>
        {error && <Alert onClose={() => setError('')}>{error}</Alert>}
        {!data && !error && <p className="text-meta text-ink-2">{t('legal.searching')}</p>}
        {data?.bllokuar && <Alert tone="teal">{t('articles.locked')}</Alert>}
        {data && !data.mund_te_konfirmoje && !data.bllokuar && <Alert tone="teal">{t('articles.readOnly')}</Alert>}
        {data && <p className="text-meta text-ink-2" data-testid="pse-sugjerohen">{why}</p>}

        {data && (
          <ul className="flex flex-col gap-2.5" data-testid="nenet-sugjeruara">
            {panelArticles(data).length === 0 && <li><EmptyState title={t('legal.noResults')} hint={t('articles.emptyHint')} /></li>}
            {panelArticles(data).map((article) => {
              const checked = selected.includes(article.nr)
              return (
                <li key={article.nr} className={`flex gap-3 rounded-item border p-3 ${checked ? 'border-primary bg-primary-tint/40' : 'border-line'}`} data-nr={article.nr}>
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={!editable}
                    onChange={() => setSelected((current) => toggleId(current, article.nr))}
                    aria-label={t('articles.select', { neni: article.neni })}
                    className="mt-1 h-4 w-4 shrink-0"
                    data-testid="zgjidh-nenin"
                  />
                  <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-body font-bold text-ink">{article.neni}</span>
                      {article.ngjashmeria !== undefined && (
                        <span className={`text-meta font-bold ${article.perputhje_e_dobet ? 'text-warning' : 'text-primary'}`}>
                          {formatMatch(article.ngjashmeria)} {t('legal.match')}
                        </span>
                      )}
                      {data.konfirmuara.some((n) => n.nr_katalogut === article.nr) && (
                        <Pill tone="green">{t('articles.confirmed')}</Pill>
                      )}
                      {article.confirmedOnly && <Pill tone="neutral">{t('articles.notSuggestedNow')}</Pill>}
                    </div>
                    {article.shkelja && <p className="text-meta font-semibold text-ink">{article.shkelja}</p>}
                    {article.pershkrimi && <p className="text-meta whitespace-pre-line text-ink-2">{article.pershkrimi}</p>}
                    {article.subjekti && <p className="text-caption text-ink-2">{t('legal.source', { source: article.burimi, subject: article.subjekti })}</p>}
                    {article.perputhje_e_dobet && (
                      <div className="flex items-center gap-2 rounded-sm bg-warning-bg px-3 py-2 text-caption font-semibold text-warning" data-testid="perputhje-dobet">
                        <AlertTriangle size={14} aria-hidden="true" />
                        {t('legal.weakMatch')}
                      </div>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
        )}

        {data && (
          <div className="flex flex-col gap-1.5 rounded-item bg-sunken p-3" data-testid="nenet-konfirmuara">
            <span className="text-meta font-semibold text-ink">{t('articles.confirmedList')}</span>
            {data.konfirmuara.length === 0 && <span className="text-caption text-ink-2">{t('articles.noneConfirmed')}</span>}
            {data.konfirmuara.map((n) => (
              <span key={n.nr_katalogut} className="text-caption text-ink" data-nr={n.nr_katalogut}>
                <span className="font-semibold">{n.neni}</span>
                {' · '}
                {t('articles.confirmedBy', {
                  name: n.konfirmuar_nga ? `${n.konfirmuar_nga.emri} ${n.konfirmuar_nga.mbiemri}` : '—',
                  date: dateTime(n.konfirmuar_at),
                })}
              </span>
            ))}
          </div>
        )}

        {editable && (
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={onClose}>
              {t('common.close')}
            </Button>
            <Button onClick={confirm} disabled={saving || !selectionChanged(selected, data)} data-testid="konfirmo-nenet">
              <CheckCircle2 size={15} aria-hidden="true" />
              {saving ? t('common.saving') : t('articles.confirm')}
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}
