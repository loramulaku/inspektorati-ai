import { BookOpen, LoaderCircle, Search, TriangleAlert } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router-dom'
import { api } from '../../api/client'
import { useAuth } from '../../auth/useAuth'
import AppShell from '../../components/AppShell'
import { caseCrumbs, panelPath } from '../../nav/back'
import { Alert, Button, Card, Input, Pill } from '../../components/ui'
import { subcategoryLabel } from '../../labels'
import {
  QUERY_SOURCE,
  SEARCH_TIMEOUT_MS,
  complaintIdFromSearch,
  formatMatch,
  penaltyLines,
  searchError,
  splitResults,
} from './helpers'

/* "Baza ligjore (RAG)" (Figma 28:222): the regulation articles closest to a complaint
   or to a manual search. The AI only suggests; the inspector decides. */

function MainResult({ result }) {
  const { t } = useTranslation()
  const [fullText, setFullText] = useState(false)
  return (
    <Card className="gap-4" data-testid="rezultati-kryesor">
      <div className="flex items-center gap-2">
        <span className="rounded-tag bg-primary-tint px-[7px] py-[3px] text-eyebrow leading-none font-bold text-primary">RAG</span>
        <span className="text-eyebrow font-semibold text-ink-2 uppercase">{t('legal.bestMatch')}</span>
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

function OtherResults({ results, onSelect }) {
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
          >
            <span className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="flex items-center gap-2 text-body font-semibold text-ink">
                {r.neni}
                {r.denimi_i_pasigurt && (
                  <span className="h-[7px] w-[7px] rounded-full bg-warning" title={t('legal.uncertain')} aria-label={t('legal.uncertain')} />
                )}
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

export default function BazaLigjore() {
  const { t } = useTranslation()
  const location = useLocation()
  const { user } = useAuth()
  const complaintId = complaintIdFromSearch(location.search)
  const [query, setQuery] = useState('')
  const [results, setResults] = useState(null)
  const [complaint, setComplaint] = useState(null)
  const [selectedNr, setSelectedNr] = useState(null)
  const [loading, setLoading] = useState(Boolean(complaintId))
  const [error, setError] = useState('')
  // the complaint's lookup got no answer (timeout, server off): "Provo përsëri" asks again
  const [canRetry, setCanRetry] = useState(false)
  const [attempt, setAttempt] = useState(1)
  // Each complaint lookup is written to the audit log: ask once per complaint (and retry),
  // also when React StrictMode (development) runs the effect twice.
  const askedFor = useRef(null)

  function show(rezultatet) {
    setResults(rezultatet)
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
        show(data.rezultatet)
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
    setCanRetry(false)
    setLoading(true)
    try {
      const { data } = await api.post('/ligji/kerko', { query: query.trim() }, { timeout: SEARCH_TIMEOUT_MS })
      setComplaint(null)
      show(data.rezultatet)
    } catch (err) {
      setError(searchError(err))
    } finally {
      setLoading(false)
    }
  }

  const { main, others } = splitResults(results ?? [], selectedNr)

  return (
    <AppShell
      title={t('legal.title')}
      subtitle={t('legal.subtitle')}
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
      {canRetry && (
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
      {!loading && results?.length === 0 && <p className="text-meta text-ink-2">{t('legal.noResults')}</p>}

      {!loading && main && (
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start">
          <MainResult key={main.nr} result={main} />
          <OtherResults results={others} onSelect={setSelectedNr} />
        </div>
      )}

      {!loading && main && (
        <p className="text-caption text-ink-2">{t('legal.disclaimer')}</p>
      )}
    </AppShell>
  )
}
