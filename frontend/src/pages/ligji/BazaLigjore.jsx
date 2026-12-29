import { ArrowLeft, BookOpen, CheckCircle2, LoaderCircle, Search, TriangleAlert } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import { useAuth } from '../../auth/useAuth'
import AppShell from '../../components/AppShell'
import { useToast } from '../../components/Toast'
import { caseCrumbs, panelPath } from '../../nav/back'
import { Alert, Button, Card, Input, Loading, Pill } from '../../components/ui'
import { subcategoryLabel } from '../../labels'
import { ProcesverbalAction } from '../RastetEMia'
import { ChosenArticles } from '../kategorizim/Kompetenca'
import {
  QUERY_SOURCE,
  SEARCH_TIMEOUT_MS,
  bestMatchNr,
  complaintIdFromSearch,
  confirmationOf,
  confirmedBy,
  formatMatch,
  penaltyLines,
  readOnlyReason,
  searchError,
  splitResults,
} from './helpers'

/* "Baza ligjore (RAG)" (Figma 28:222): the regulation articles closest to a complaint
   or to a manual search. The AI only suggests; the inspector decides.
   STEP 28: opened from a request (?kerkesa=ID) it is also where the case's articles are confirmed:
   the suggestions come first, and the open article — suggested or searched — has "Konfirmo këtë
   nen" beside it, then "✓ Konfirmuar" and "Hiq". Without ?kerkesa it only searches.
   STEP 41: "Gjej nenin" is the inspector's: the director opening it for a request sees only the articles the
   inspector chose, read-only (no search, no suggestions). */

/** "Rezultati më i përputhshëm": only on the article with the highest score, open or in the list. */
function BestMatchLabel() {
  const { t } = useTranslation()
  return (
    <span className="text-eyebrow font-semibold text-ink-2 uppercase" data-testid="me-i-perputhshmi">
      {t('legal.bestMatch')}
    </span>
  )
}

function ConfirmedBadge({ confirmation }) {
  const { t } = useTranslation()
  return (
    <span title={confirmedBy(t, confirmation)} data-testid="konfirmuar">
      <Pill tone="green">{t('articles.confirmed')}</Pill>
    </span>
  )
}

function RemoveButton({ nr, neni, disabled, onRemove }) {
  const { t } = useTranslation()
  return (
    <button
      type="button"
      onClick={() => onRemove(nr)}
      disabled={disabled}
      aria-label={t('articles.removeLabel', { neni })}
      className="rounded-sm px-1.5 py-1 text-meta font-semibold text-danger hover:underline focus-visible:ring-[3px] focus-visible:ring-danger/30 focus-visible:outline-none disabled:opacity-50"
      data-testid="hiq-nenin"
    >
      {t('articles.remove')}
    </button>
  )
}

/** Beside the open article: "Konfirmo këtë nen", or "✓ Konfirmuar" with "Hiq". */
function ArticleDecision({ result, complaint, busy, onConfirm, onRemove }) {
  const { t } = useTranslation()
  const confirmation = confirmationOf(complaint, result.nr)
  if (confirmation) {
    return (
      <span className="flex items-center gap-1.5">
        <ConfirmedBadge confirmation={confirmation} />
        {complaint.mund_te_konfirmoje && <RemoveButton nr={result.nr} neni={result.neni} disabled={busy} onRemove={onRemove} />}
      </span>
    )
  }
  if (!complaint.mund_te_konfirmoje) return null
  return (
    <Button size="sm" onClick={() => onConfirm(result.nr)} disabled={busy} data-testid="konfirmo-nenin">
      <CheckCircle2 size={16} aria-hidden="true" />
      {busy ? t('common.saving') : t('articles.confirm')}
    </Button>
  )
}

/** The case's confirmed articles (also the ones outside the current results, so each can be
    undone) and where to go next: back to the case, or on to the procesverbal. */
function CaseArticles({ complaint, role, busy, onRemove, onError }) {
  const { t } = useTranslation()
  const reason = readOnlyReason(complaint)
  const rows = complaint.konfirmuara
  // only an inspector creates the procesverbal; anyone here may open an existing one
  const nextStep = rows.length > 0 && (complaint.procesverbal_id || (role === 'inspektor' && complaint.mund_te_konfirmoje))
  return (
    <Card data-testid="nenet-konfirmuara">
      <h2 className="text-card-title font-bold text-ink">{t('articles.confirmedList')}</h2>
      {rows.length === 0 && <p className="text-meta text-ink-2">{t('articles.noneConfirmed')}</p>}
      {rows.length > 0 && (
        <ul className="flex flex-col gap-2">
          {rows.map((article) => (
            <li key={article.nr_katalogut} className="flex items-start gap-2 rounded-item bg-success-bg/60 px-3 py-2" data-nr={article.nr_katalogut}>
              <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="text-body font-semibold text-ink">✓ {article.neni}</span>
                <span className="text-caption text-ink-2">{confirmedBy(t, article)}</span>
              </span>
              {complaint.mund_te_konfirmoje && <RemoveButton nr={article.nr_katalogut} neni={article.neni} disabled={busy} onRemove={onRemove} />}
            </li>
          ))}
        </ul>
      )}
      {reason && <Alert tone="teal">{t(reason)}</Alert>}
      <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3">
        <Button size="sm" variant="secondary" to={`/kerkesat/${complaint.kerkesa_id}/kategorizim`} data-testid="kthehu-te-rasti">
          <ArrowLeft size={14} aria-hidden="true" />
          {t('articles.backToCase', { numri: complaint.numri_gjurmimit })}
        </Button>
        {nextStep && (
          <ProcesverbalAction
            item={{ id: complaint.kerkesa_id, status: complaint.status, procesverbal_id: complaint.procesverbal_id, nenet_numri: rows.length }}
            onError={onError}
          />
        )}
      </div>
    </Card>
  )
}

/** `best`: it has the highest score; `decision`: what stands beside its title (only for a case). */
function MainResult({ result, best, decision }) {
  const { t } = useTranslation()
  const [fullText, setFullText] = useState(false)
  return (
    <Card className="gap-4" data-testid="rezultati-kryesor" data-nr={result.nr}>
      <div className="flex items-center gap-2">
        <span className="rounded-tag bg-primary-tint px-[7px] py-[3px] text-eyebrow leading-none font-bold text-primary">RAG</span>
        {best && <BestMatchLabel />}
        <div className="flex-1" />
        <span className="text-card-title font-bold text-primary" data-testid="perputhja">
          {formatMatch(result.ngjashmeria)}
        </span>
        <span className="text-caption text-ink-2">{t('legal.match')}</span>
      </div>

      {result.perputhje_e_dobet && (
        // a weak match is never presented as the article: the inspector checks it
        <div className="flex items-center gap-2 rounded-sm bg-warning-bg px-3 py-[9px] text-meta font-semibold text-warning" data-testid="perputhje-dobet">
          <TriangleAlert size={15} />
          {t('legal.weakMatch')}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2.5">
        <h2 className="text-page-title font-bold text-ink" data-testid="neni-kryesor">
          {result.neni}
        </h2>
        <Pill tone="teal">{result.kategoria}</Pill>
        {decision}
      </div>

      <blockquote className="rounded-btn-lg bg-quote px-4 py-3.5 text-body-lg text-ink">“{result.shkelja}”</blockquote>

      {result.pershkrimi && (
        <div className="flex flex-col items-start gap-2">
          <button type="button" onClick={() => setFullText((v) => !v)} className="text-meta font-semibold text-primary hover:underline">
            {fullText ? t('legal.hideFull') : t('legal.showFull')}
          </button>
          {fullText && <p className="text-body whitespace-pre-line text-ink-2">{result.pershkrimi}</p>}
        </div>
      )}

      <div className="h-px bg-line" />

      <div className="flex flex-col gap-2.5">
        <span className="text-eyebrow font-semibold text-ink-2 uppercase">{t('legal.penalty')}</span>
        {result.denimi_i_pasigurt && (
          <div className="flex items-center gap-2 rounded-sm bg-warning-bg px-3 py-[9px] text-meta font-semibold text-warning" data-testid="denimi-pasigurt">
            <TriangleAlert size={15} />
            {t('legal.uncertain')}
          </div>
        )}
        {penaltyLines(result).map((line) => (
          <div key={line.label} className="flex gap-3">
            <span className="w-[120px] shrink-0 text-meta font-medium text-ink-2">{line.label}</span>
            <span className={`min-w-0 text-body font-semibold ${result.denimi_i_pasigurt ? 'text-warning' : 'text-ink'}`}>{line.value}</span>
          </div>
        ))}
      </div>

      <p className="flex items-center gap-1.5 text-caption text-ink-2">
        <BookOpen size={13} /> {t('legal.source', { source: result.burimi, subject: result.subjekti })}
      </p>
    </Card>
  )
}

function OtherResults({ results, bestNr, complaint, onSelect }) {
  const { t } = useTranslation()
  return (
    <Card data-testid="nene-te-tjera">
      <h2 className="text-card-title font-bold text-ink">{t('legal.similar')}</h2>
      {results.length === 0 && <p className="text-meta text-ink-2">{t('legal.noOthers')}</p>}
      <div className="flex flex-col gap-2">
        {results.map((r) => (
          <button
            key={r.nr}
            type="button"
            onClick={() => onSelect(r.nr)}
            className="flex w-full items-start gap-3 rounded-item border border-transparent bg-sunken px-3.5 py-2.5 text-left hover:border-line-strong"
            data-nr={r.nr}
          >
            <span className="flex min-w-0 flex-1 flex-col gap-0.5">
              {r.nr === bestNr && <BestMatchLabel />}
              <span className="flex items-center gap-2 text-body font-semibold text-ink">
                {r.neni}
                {r.denimi_i_pasigurt && (
                  <span className="h-[7px] w-[7px] rounded-full bg-warning" title={t('legal.uncertain')} aria-label={t('legal.uncertain')} />
                )}
                {confirmationOf(complaint, r.nr) && <ConfirmedBadge confirmation={confirmationOf(complaint, r.nr)} />}
              </span>
              <span className="line-clamp-2 text-caption text-ink-2">{r.shkelja}</span>
            </span>
            <span className={`shrink-0 text-meta font-bold ${r.perputhje_e_dobet ? 'text-warning' : 'text-primary'}`}>
              {formatMatch(r.ngjashmeria)}
              {r.perputhje_e_dobet && <span className="block text-caption font-semibold">{t('legal.weak')}</span>}
            </span>
          </button>
        ))}
      </div>
    </Card>
  )
}

/** STEP 41: the director's view of a request's articles — the inspector's choice, read-only. */
function ChosenForCase({ complaintId }) {
  const { t } = useTranslation()
  const { user } = useAuth()
  const [detail, setDetail] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let current = true
    api
      .get(`/kerkesa/${complaintId}`)
      .then(({ data }) => current && setDetail(data))
      .catch((err) => current && setError(errorMessage(err)))
    return () => {
      current = false
    }
  }, [complaintId])
  return (
    <AppShell
      title={t('articles.chosenTitle')}
      subtitle={t('articles.chosenSubtitle')}
      back={`/kerkesat/${complaintId}/kategorizim`}
      crumbs={caseCrumbs(user.role, { id: complaintId, numri: detail?.numri_gjurmimit ?? `#${complaintId}` }, { key: 'articles.chosenTitle' })}
    >
      {error && <Alert>{error}</Alert>}
      <Card data-testid="nenet-e-inspektorit">
        {!detail && !error && <Loading />}
        {detail && <ChosenArticles articles={detail.nenet_konfirmuara} />}
        <div className="border-t border-line pt-3">
          <Button size="sm" variant="secondary" to={`/kerkesat/${complaintId}/kategorizim`} data-testid="kthehu-te-rasti">
            <ArrowLeft size={14} aria-hidden="true" />
            {t('articles.backToCase', { numri: detail?.numri_gjurmimit ?? `#${complaintId}` })}
          </Button>
        </div>
      </Card>
    </AppShell>
  )
}

export default function BazaLigjore() {
  const location = useLocation()
  const { user } = useAuth()
  const complaintId = complaintIdFromSearch(location.search)
  if (complaintId && user.role === 'drejtor') return <ChosenForCase complaintId={complaintId} />
  return <LegalSearch complaintId={complaintId} />
}

function LegalSearch({ complaintId }) {
  const { t } = useTranslation()
  const { user } = useAuth()
  const [query, setQuery] = useState('')
  const [complaint, setComplaint] = useState(null) // the case, its suggested and its confirmed articles
  const [found, setFound] = useState(null) // the last manual search: { query, rezultatet }
  const [selectedNr, setSelectedNr] = useState(null)
  const [loading, setLoading] = useState(Boolean(complaintId))
  const [error, setError] = useState('')
  // the complaint's lookup got no answer (timeout, server off): "Provo përsëri" asks again
  const [canRetry, setCanRetry] = useState(false)
  const [attempt, setAttempt] = useState(1)
  // Each complaint lookup is written to the audit log: ask once per complaint (and retry),
  // also when React StrictMode (development) runs the effect twice.
  const askedFor = useRef(null)
  const [busy, setBusy] = useState(false) // a confirmation / removal is being saved
  const toast = useToast()

  function show(search) {
    setFound(search)
    setSelectedNr(null)
  }

  useEffect(() => {
    const asking = `${complaintId}:${attempt}`
    if (!complaintId || askedFor.current === asking) return
    askedFor.current = asking
    api
      .get(`/kerkesa/${complaintId}/nenet`, { timeout: SEARCH_TIMEOUT_MS })
      .then(({ data }) => {
        setComplaint(data)
        show(null)
      })
      .catch((err) => {
        setError(searchError(err))
        setCanRetry(!err.response)
      })
      .finally(() => setLoading(false))
  }, [complaintId, attempt])

  function retry() {
    setError('')
    setCanRetry(false)
    setLoading(true)
    setAttempt((n) => n + 1)
  }

  async function search(event) {
    event.preventDefault()
    setError('')
    if (query.trim().length < 3) {
      setError(t('legal.tooShort'))
      return
    }
    setLoading(true)
    try {
      const { data } = await api.post('/ligji/kerko', { query: query.trim() }, { timeout: SEARCH_TIMEOUT_MS })
      show(data)
    } catch (err) {
      setError(searchError(err))
    } finally {
      setLoading(false)
    }
  }

  /** Confirm ("post") or undo ("delete") one article; the answer is the case's new list. */
  async function decide(method, nr) {
    setError('')
    setBusy(true)
    try {
      const { data } = await api[method](`/kerkesa/${complaintId}/nenet/${nr}`)
      setComplaint((current) => ({ ...current, konfirmuara: data.konfirmuara }))
      toast(t(method === 'post' ? 'articles.saved' : 'articles.removed'))
    } catch (err) {
      setError(errorMessage(err))
      if ([404, 409].includes(err.response?.status)) {
        // a colleague changed the articles meanwhile: show the case's current ones
        api
          .get(`/kerkesa/${complaintId}`)
          .then(({ data }) => setComplaint((current) => ({ ...current, konfirmuara: data.nenet_konfirmuara })))
          .catch(() => {})
      }
    } finally {
      setBusy(false)
    }
  }

  // the search's results, else what is suggested for the case
  const results = found?.rezultatet ?? complaint?.rezultatet ?? null
  const { main, others } = splitResults(results ?? [], selectedNr)
  const bestNr = bestMatchNr(results ?? [])
  const caseArticles = complaint && (
    <CaseArticles complaint={complaint} role={user.role} busy={busy} onRemove={(nr) => decide('delete', nr)} onError={setError} />
  )

  return (
    <AppShell
      title={t('legal.title')}
      subtitle={user.role === 'drejtor' ? t('legal.subtitleBrowse') : t('legal.subtitle')}
      back={complaintId ? `/kerkesat/${complaintId}/kategorizim` : panelPath(user.role)}
      crumbs={complaintId
        ? caseCrumbs(user.role, { id: complaintId, numri: complaint?.numri_gjurmimit ?? `#${complaintId}` }, { key: 'legal.title' })
        : [{ key: 'nav.panel', to: panelPath(user.role) }, { key: 'legal.title' }]}
    >
      <form onSubmit={search} className="flex gap-2.5" role="search">
        <div className="relative flex-1">
          <Search size={16} className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-ink-3" />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t('legal.searchPlaceholder')}
            aria-label={t('legal.searchLabel')}
            maxLength={1000}
            className="pl-10"
          />
        </div>
        <Button type="submit" disabled={loading}>
          {t('legal.search')}
        </Button>
      </form>

      {complaint && (
        <Alert tone="teal">
          {t('legal.forComplaint')}{' '}
          <Link to={`/kerkesat/${complaint.kerkesa_id}/kategorizim`} className="font-bold underline">
            {complaint.numri_gjurmimit}
          </Link>{' '}
          · {t('legal.query')}: {t(QUERY_SOURCE[complaint.burimi_i_pyetjes])} — “{complaint.pyetja}”{' '}
          · <span data-testid="fusha">{t('legal.scope')}: {complaint.fusha ? subcategoryLabel(t, complaint.fusha) : t('legal.wholeCatalog')}</span>
        </Alert>
      )}
      {error && <Alert>{error}</Alert>}
      {canRetry && !loading && (
        <Button variant="secondary" onClick={retry} className="self-start" data-testid="provo-perseri">
          {t('legal.retry')}
        </Button>
      )}

      {loading && (
        <div className="flex items-center gap-2.5 rounded-btn-lg bg-primary-tint px-4 py-3.5 text-body font-medium text-primary" role="status">
          <LoaderCircle size={18} className="animate-spin" />
          {t('legal.searching')}
        </div>
      )}

      {!loading && results === null && !error && (
        <p className="text-meta text-ink-2">{t('legal.intro')}</p>
      )}

      {!loading && complaint && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <h2 className="text-card-title font-bold text-ink" data-testid="titulli-rezultateve">
            {found ? t('articles.searchResults', { query: found.query }) : t('articles.suggested')}
          </h2>
          {found && (
            <button type="button" onClick={() => show(null)} className="text-meta font-semibold text-primary hover:underline" data-testid="shfaq-sugjerimet">
              {t('articles.showSuggested')}
            </button>
          )}
        </div>
      )}
      {!loading && results?.length === 0 && <p className="text-meta text-ink-2">{t('legal.noResults')}</p>}

      {!loading && main && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start">
          <MainResult
            key={main.nr}
            result={main}
            best={main.nr === bestNr}
            decision={complaint && (
              <ArticleDecision
                result={main}
                complaint={complaint}
                busy={busy}
                onConfirm={(nr) => decide('post', nr)}
                onRemove={(nr) => decide('delete', nr)}
              />
            )}
          />
          <div className="flex flex-col gap-5">
            {caseArticles}
            <OtherResults results={others} bestNr={bestNr} complaint={complaint} onSelect={setSelectedNr} />
          </div>
        </div>
      )}
      {!loading && !main && caseArticles}

      {!loading && main && (
        <p className="text-caption text-ink-2">{t('legal.disclaimer')}</p>
      )}
    </AppShell>
  )
}
