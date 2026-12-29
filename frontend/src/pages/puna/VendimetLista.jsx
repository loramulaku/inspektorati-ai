import { Eye, Gavel, PencilLine } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, EmptyState, ItemCard, Loading, Pill } from '../../components/ui'
import { subcategoryLabel } from '../../labels'
import useLive from '../../utils/useLive'
import { STATUS_TONE, pdfName } from '../vendim/helpers'
import { docDate } from '../vendim/tekst'
import { applyFilters, choices, hasFilters, readFilters } from './filters'
import ListToolbar, { ListTabs } from './ListToolbar'
import { decisionPath } from './routes'
import { PdfActions } from './ProcesverbaletLista'
import { decisionStatuses } from './work'

/* "Vendimet" (STEP 40).
   - The inspector: the team's decisions — drafts, issued, annulled (tabs). Open → the document, edit (a draft
     freely, an issued one through "Korrigjo vendimin"), print / download.
   - The director ("Vendimet e përfunduara"): the issued and annulled ones only (the server sends no draft),
     read-only — view, print, download — with the search and the filters. Personal numbers and VIN masked. */

const INSPECTOR_TABS = [{ key: 'draft' }, { key: 'leshuar' }, { key: 'anuluar' }]
const DIRECTOR_STATUSES = ['leshuar', 'paguar', 'anuluar']

function Row({ row, director, onError }) {
  const { t } = useTranslation()
  const draft = row.statusi === 'draft'
  return (
    <ItemCard as="li" className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3" data-testid="vendim-rresht" data-id={row.id} data-status={row.statusi}>
      <Link to={decisionPath(director ? 'drejtor' : 'inspektor', row.id)} className="flex min-w-0 flex-[1_1_22rem] flex-col gap-1 rounded-item hover:bg-sunken">
        <span className="flex flex-wrap items-center gap-2">
          <span className="text-body font-semibold text-ink">
            {row.numri ?? t('fineDecision.status.draft')} · {row.pala ?? '—'} · {row.shuma ? `${row.shuma} €` : '—'}
          </span>
          <Pill tone={STATUS_TONE[row.statusi]}>{t(`fineDecision.status.${row.statusi}`)}</Pill>
          {row.paguar_data && <Pill tone="green">{t('fineDecision.list.paid')}</Pill>}
        </span>
        <span className="truncate text-meta text-ink-2" data-testid="rreshti-detaje">
          {row.numri_serik} · {row.numri_gjurmimit} · {t(`fineDecision.scenarioShort.${row.skenari}`)}
          {row.kategoria && ` · ${subcategoryLabel(t, row.kategoria)}`}
          {row.nr_personal && ` · ${t('fineDecision.fields.pala.nr_personal')} ${row.nr_personal}`}
          {row.vin && ` · VIN ${row.vin}`}
        </span>
        <span className="text-caption text-ink-2">
          {[row.data_vendimit ? docDate(row.data_vendimit) : null, row.inspektoret?.join(', ')].filter(Boolean).join(' · ')}
        </span>
      </Link>
      <span className="flex flex-wrap items-center gap-2" data-testid="veprimet">
        <Button size="sm" variant={draft ? 'primary' : 'secondary'} to={`/vendim-gjobe/${row.id}`} data-testid={draft ? 'vazhdo' : 'shiko'}>
          {draft ? <PencilLine size={14} aria-hidden="true" /> : <Eye size={14} aria-hidden="true" />}
          {draft ? t('work.decision.continue') : t('work.view')}
        </Button>
        {!draft && (
          <PdfActions path={`/vendim-gjobe/${row.id}/pdf`} name={pdfName({ ...row, numri_shfaqur: row.numri })} title={row.numri ?? ''} onError={onError} />
        )}
      </span>
    </ItemCard>
  )
}

export default function VendimetLista({ director = false }) {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const wanted = params.get('tab')
  const tab = director ? null : INSPECTOR_TABS.some((x) => x.key === wanted) ? wanted : 'draft'
  const filters = readFilters(params)
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')
  const seq = useRef(0)

  const load = useCallback(() => {
    const mine = ++seq.current
    api
      .get('/vendimet-gjobe')
      .then(({ data }) => mine === seq.current && setRows(data))
      .catch((err) => mine === seq.current && setError(errorMessage(err)))
  }, [])
  useEffect(() => load(), [load])
  useLive(load, 10000)

  // the director never gets a draft from the server; the filter is a second guard
  const ofTab = (rows ?? []).filter((r) => (director ? r.statusi !== 'draft' : r.statusi === tab))
  const shown = applyFilters(ofTab, filters, (r) => ({
    texts: [r.numri, r.pala, r.numri_serik, r.numri_gjurmimit, ...(r.inspektoret ?? []), r.kategoria ? subcategoryLabel(t, r.kategoria) : ''],
    inspectors: r.inspektoret,
    subcategory: r.kategoria,
    status: decisionStatuses(r),
    day: r.data_vendimit ?? r.leshuar_at,
  }))
  const counts = Object.fromEntries(INSPECTOR_TABS.map(({ key }) => [key, (rows ?? []).filter((r) => r.statusi === key).length]))
  const selects = director
    ? [
        { key: 'inspektori', label: t('work.filters.inspector'), options: choices(ofTab.map((r) => r.inspektoret ?? [])).map((n) => ({ value: n, label: n })) },
        { key: 'nenkategoria', label: t('work.filters.subcategory'), options: choices(ofTab.map((r) => r.kategoria)).map((s) => ({ value: s, label: subcategoryLabel(t, s) })) },
        { key: 'statusi', label: t('work.filters.status'), options: DIRECTOR_STATUSES.map((s) => ({ value: s, label: t(`work.decision.statuses.${s}`) })) },
      ]
    : [{ key: 'nenkategoria', label: t('work.filters.subcategory'), options: choices(ofTab.map((r) => r.kategoria)).map((s) => ({ value: s, label: subcategoryLabel(t, s) })) }]

  return (
    <AppShell section={director ? 'nav.decisionsDone' : 'nav.decisions'} title={director ? t('work.decisions.doneTitle') : t('work.decisions.title')} subtitle={director ? t('work.decisions.doneSubtitle') : t('work.decisions.subtitle')}>
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      <div className="flex flex-wrap items-end justify-between gap-3">
        {!director && <ListTabs tabs={INSPECTOR_TABS} active={tab} counts={counts} label={(key) => t(`work.decisions.tabs.${key}`)} />}
        <ListToolbar placeholder={t('fineDecision.list.search')} selects={selects} dates={director} />
      </div>
      <section data-testid="vendimet-gjobe" data-loaded={rows ? 'true' : 'false'} data-tab={tab ?? 'perfunduar'} className="flex flex-col">
        {!rows && !error && <Card><Loading /></Card>}
        {rows && shown.length === 0 && (
          <Card>
            {hasFilters(filters)
              ? <EmptyState icon={Gavel} title={t('common.noMatches')} hint={t('common.noMatchesHint')} testid="pa-rezultate" />
              : <EmptyState icon={Gavel} title={director ? t('work.decisions.doneEmpty') : t(`work.decisions.empty.${tab}`)} hint={director ? t('work.decisions.doneEmptyHint') : t('fineDecision.list.emptyHint')} />}
          </Card>
        )}
        {shown.length > 0 && (
          <ul className="flex flex-col gap-2.5">
            {shown.map((row) => (
              <Row key={row.id} row={row} director={director} onError={setError} />
            ))}
          </ul>
        )}
      </section>
    </AppShell>
  )
}
