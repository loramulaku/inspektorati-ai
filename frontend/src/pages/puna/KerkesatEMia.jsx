import { ArrowRight, Briefcase, CalendarClock, FilePlus2, FileText, Scale, Users } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, EmptyState, ItemCard, Loading, Pill } from '../../components/ui'
import { statusLabel, statusTone, subcategoryLabel } from '../../labels'
import useLive from '../../utils/useLive'
import { shortDate } from '../caktimi/helpers'
import { deadlineTone } from '../evidenca/helpers'
import { applyFilters, choices, hasFilters, readFilters } from './filters'
import ListToolbar, { ListTabs } from './ListToolbar'
import NenetDialog from './NenetDialog'
import { EscalationBadge } from '../kategorizim/Kompetenca'
import { canFindArticles, nextStep, procesverbalStep } from './work'

/* "Kërkesat e mia" (STEP 40): the requests the director assigned to this inspector (alone or in a team),
   refreshed while open, so a new one shows at once. Each row: its state at a glance and the two actions of
   the flow — "Gjej nenin" (the articles) and "Krijo procesverbal" (prefilled from the request; it reminds
   to find the article first). The cancelled ones are a tab of their own. */

const TABS = [{ key: 'aktive' }, { key: 'anuluara' }]

function Deadline({ afati }) {
  const { t } = useTranslation()
  if (!afati?.afati_efektiv) return null
  const tone = deadlineTone(afati.gjendja_afatit)
  return (
    <span className="inline-flex items-center gap-1 text-caption text-ink-2" data-testid="afati">
      <CalendarClock size={13} aria-hidden="true" />
      {t('assignment.deadline', { date: shortDate(afati.afati_efektiv) })}
      {afati.dite_mbetur !== null && afati.dite_mbetur !== undefined && (
        <Pill tone={tone ?? 'neutral'}>
          {afati.dite_mbetur < 0 ? t('register.overdueBy', { count: -afati.dite_mbetur }) : t('register.daysLeft', { count: afati.dite_mbetur })}
        </Pill>
      )}
    </span>
  )
}

/** "Krijo procesverbal" / "Vazhdo procesverbalin" / "Hap procesverbalin". Without an article it asks first. */
export function ProcesverbalButton({ item, onFindArticles, onError }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [remind, setRemind] = useState(false)
  const running = useRef(false) // a double click creates one procesverbal, never two requests
  const step = procesverbalStep(item)
  if (!step) return null
  if (step !== 'create') {
    return (
      <Button size="sm" variant={step === 'continue' ? 'primary' : 'secondary'} to={`/procesverbal/${item.procesverbal_id}`} data-testid="hap-procesverbal" data-step={step}>
        <FileText size={14} aria-hidden="true" />
        {step === 'continue' ? t('work.procesverbal.continue') : t('procesverbal.open')}
      </Button>
    )
  }

  async function create() {
    if (running.current) return
    running.current = true
    setBusy(true)
    setRemind(false)
    try {
      const { data } = await api.post(`/kerkesa/${item.id}/procesverbal`)
      navigate(`/procesverbal/${data.id}`)
    } catch (err) {
      const existing = err.response?.data?.procesverbal_id
      if (existing) navigate(`/procesverbal/${existing}`)
      else onError(errorMessage(err))
      running.current = false
      setBusy(false)
    }
  }

  return (
    <>
      <Button size="sm" onClick={() => (item.nenet_numri > 0 ? create() : setRemind(true))} disabled={busy} data-testid="krijo-procesverbal">
        <FilePlus2 size={14} aria-hidden="true" />
        {busy ? t('common.saving') : t('procesverbal.create')}
      </Button>
      {remind && (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-ink/40 px-4" onMouseDown={() => setRemind(false)}>
          <div role="alertdialog" aria-modal="true" aria-label={t('work.procesverbal.noArticleTitle')} data-testid="pa-nen-dialog"
            onMouseDown={(event) => event.stopPropagation()}
            onKeyDown={(event) => event.key === 'Escape' && setRemind(false)}
            className="flex w-full max-w-[460px] flex-col gap-3 rounded-card border border-line bg-surface px-5 py-[18px] shadow-xl">
            <h2 className="text-card-title font-bold text-ink">{t('work.procesverbal.noArticleTitle')}</h2>
            <p className="text-body text-ink-2">{t('work.procesverbal.noArticleText')}</p>
            <div className="mt-1 flex flex-wrap justify-end gap-2">
              <Button variant="secondary" onClick={create} data-testid="krijo-pa-nen">
                {t('work.procesverbal.createAnyway')}
              </Button>
              {onFindArticles && (
                <Button autoFocus onClick={() => { setRemind(false); onFindArticles() }} data-testid="pa-nen-gjej">
                  <Scale size={14} aria-hidden="true" />
                  {t('work.articles.find')}
                </Button>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  )
}

export function RequestRow({ item, onFindArticles, onError }) {
  const { t } = useTranslation()
  const step = nextStep(item)
  const team = item.ekipi?.length > 1
  const active = item.status !== 'anuluar'
  return (
    <ItemCard as="li" className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3" data-testid="kerkese-rresht" data-id={item.id} data-step={step}>
      <Link to={`/kerkesat/${item.id}/kategorizim`} className="flex min-w-0 flex-[1_1_22rem] flex-col gap-1 rounded-item hover:bg-sunken">
        <span className="flex flex-wrap items-center gap-2">
          <span className="text-body font-semibold text-ink" data-testid="numri">
            {item.numri_gjurmimit}
          </span>
          <Pill tone={statusTone('kerkesa', item.status)}>{statusLabel(t, item.status)}</Pill>
          {active && (item.nenet_numri > 0
            ? <span data-testid="nenet-numri" data-count={item.nenet_numri}><Pill tone="teal">{t('work.articles.count', { count: item.nenet_numri })}</Pill></span>
            : <span data-testid="nenet-numri" data-count="0"><Pill tone="amber">{t('work.articles.noneYet')}</Pill></span>)}
          {active && <EscalationBadge item={item} />}
          {item.anulim_kerkuar && <Pill tone="amber">{t('cancellation.requested')}</Pill>}
          {team && (
            <span className="inline-flex items-center gap-1 text-caption text-ink-2" data-testid="ekip">
              <Users size={13} aria-hidden="true" />
              {t('work.team', { count: item.ekipi.length })}
            </span>
          )}
        </span>
        <span className="truncate text-meta text-ink-2">
          {[item.kategoria ? subcategoryLabel(t, item.kategoria) : t(`types.${item.lloji}`), item.lokacioni, item.caktuar_at ? t('work.assignedOn', { date: shortDate(item.caktuar_at.slice(0, 10)) }) : null].filter(Boolean).join(' · ')}
        </span>
        {active && <Deadline afati={item.afati} />}
      </Link>
      {active && (
        <span className="flex flex-wrap items-center gap-2" data-testid="veprimet">
          {canFindArticles(item) && (
            <Button size="sm" variant={step === 'articles' ? 'primary' : 'secondary'} onClick={() => onFindArticles(item)} data-testid="gjej-nenin">
              <Scale size={14} aria-hidden="true" />
              {t('work.articles.find')}
            </Button>
          )}
          <ProcesverbalButton item={item} onFindArticles={() => onFindArticles(item)} onError={onError} />
          <ArrowRight size={16} className="text-ink-3 max-sm:hidden" aria-hidden="true" />
        </span>
      )}
    </ItemCard>
  )
}

export default function KerkesatEMia() {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const tab = params.get('tab') === 'anuluara' ? 'anuluara' : 'aktive'
  const filters = readFilters(params)
  const [lists, setLists] = useState(null)
  const [error, setError] = useState('')
  const [articlesFor, setArticlesFor] = useState(null)
  const seq = useRef(0)

  const load = useCallback(() => {
    const mine = ++seq.current
    Promise.all([api.get('/kerkesa/te-miat'), api.get('/kerkesa/anuluara')])
      .then(([active, cancelled]) => {
        if (mine !== seq.current) return // an older answer arriving late never overwrites a newer one
        setLists({ aktive: active.data, anuluara: cancelled.data })
        setError('')
      })
      .catch((err) => mine === seq.current && setError(errorMessage(err)))
  }, [])
  useEffect(() => load(), [load])
  useLive(load)

  const rows = lists?.[tab] ?? null
  const shown = applyFilters(rows, filters, (r) => ({
    texts: [r.numri_gjurmimit, r.lokacioni, r.teksti, r.permbledhja, r.kategoria ? subcategoryLabel(t, r.kategoria) : ''],
    subcategory: r.kategoria,
    status: r.status,
  }))
  const subcategories = choices((lists?.aktive ?? []).concat(lists?.anuluara ?? []).map((r) => r.kategoria))
  const statuses = choices((rows ?? []).map((r) => r.status))

  return (
    <AppShell section="nav.myRequests" title={t('work.requests.title')} subtitle={t('work.requests.subtitle')}>
      {error && <Alert>{error}</Alert>}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <ListTabs tabs={TABS} active={tab} counts={{ aktive: lists?.aktive.length, anuluara: lists?.anuluara.length }} label={(key) => t(`work.requests.tabs.${key}`)} />
        <ListToolbar
          placeholder={t('work.requests.search')}
          selects={[
            { key: 'nenkategoria', label: t('work.filters.subcategory'), options: subcategories.map((s) => ({ value: s, label: subcategoryLabel(t, s) })) },
            { key: 'statusi', label: t('work.filters.status'), options: statuses.map((s) => ({ value: s, label: statusLabel(t, s) })) },
          ]}
        />
      </div>
      <section data-testid="kerkesat-e-mia" data-loaded={lists ? 'true' : 'false'} className="flex flex-col">
        {!lists && !error && <Card><Loading /></Card>}
        {rows && shown.length === 0 && (
          <Card>
            {hasFilters(filters)
              ? <EmptyState icon={Briefcase} title={t('common.noMatches')} hint={t('common.noMatchesHint')} testid="pa-rezultate" />
              : <EmptyState icon={Briefcase} title={t(`work.requests.empty.${tab}`)} hint={t(`work.requests.emptyHint.${tab}`)} />}
          </Card>
        )}
        {shown.length > 0 && (
          <ul className="flex flex-col gap-2.5" data-testid={tab}>
            {shown.map((item) => (
              <RequestRow key={item.id} item={item} onFindArticles={setArticlesFor} onError={setError} />
            ))}
          </ul>
        )}
      </section>
      {articlesFor && <NenetDialog kerkesaId={articlesFor.id} onClose={() => setArticlesFor(null)} onSaved={load} />}
    </AppShell>
  )
}
