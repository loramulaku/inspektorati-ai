import { Download, Eye, FileText, Printer } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, EmptyState, IconButton, ItemCard, Loading, Pill } from '../../components/ui'
import { statusLabel, statusTone, subcategoryLabel } from '../../labels'
import { dateTime } from '../../utils/date'
import { downloadFile } from '../../utils/download'
import useLive from '../../utils/useLive'
import { shortDate } from '../caktimi/helpers'
import PdfShikuesi from '../procesverbal/PdfShikuesi'
import GjeneroVendim from '../vendim/GjeneroVendim'
import { applyFilters, choices, hasFilters, readFilters } from './filters'
import ListToolbar, { ListTabs } from './ListToolbar'
import { decisionStep } from './work'

/* "Procesverbalet" (STEP 40).
   - The inspector: their procesverbale, drafts and confirmed ones (tabs). A draft: "Vazhdo". A confirmed one:
     "Gjenero vendim" (the STEP 35 generator) or "Hap vendimin"; STEP 43: on every confirmed one — without the
     measure Gjobë it is disabled and says so (the decision logic is unchanged: only a fine has a decision).
   - The director ("Procesverbalet e përfunduara"): the confirmed ones only (the server sends no draft),
     read-only — view, print, download — with the search and the filters. */

const INSPECTOR_TABS = [{ key: 'draft' }, { key: 'perfunduar' }]

function pdfPath(row) {
  return `/procesverbal/${row.id}/pdf`
}

export function PdfActions({ path, name, title, onError }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  async function download() {
    setBusy(true)
    try {
      await downloadFile(path, name)
    } catch (err) {
      onError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <IconButton label={t('work.print')} onClick={() => setOpen(true)} className="border border-line" data-testid="printo-rresht">
        <Printer size={16} aria-hidden="true" />
      </IconButton>
      <IconButton label={t('work.download')} onClick={download} disabled={busy} align="end" className="border border-line" data-testid="shkarko-rresht">
        <Download size={16} aria-hidden="true" />
      </IconButton>
      {open && <PdfShikuesi path={path} title={title} onClose={() => setOpen(false)} />}
    </>
  )
}

function Row({ row, director, onError }) {
  const { t } = useTranslation()
  const step = decisionStep(row)
  const fine = row.vendim_gjobe
  return (
    <ItemCard as="li" className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3" data-testid="procesverbal-rresht" data-id={row.id} data-status={row.status} data-decision={step ?? ''}>
      <Link to={`/procesverbal/${row.id}`} className="flex min-w-0 flex-[1_1_22rem] flex-col gap-1 rounded-item hover:bg-sunken">
        <span className="flex flex-wrap items-center gap-2">
          <span className="text-body font-semibold text-ink">
            {row.numri_serik} · {row.numri_gjurmimit}
          </span>
          <Pill tone={statusTone('procesverbal', row.status)}>{t(`procesverbal.status.${row.status}`)}</Pill>
          {row.masa && <span data-testid="masa"><Pill tone={step ? 'teal' : 'neutral'}>{row.masa}</Pill></span>}
          {fine?.statusi && (
            <span data-testid="vendim-statusi-rresht" data-status={fine.statusi}>
              <Pill tone={{ draft: 'amber', leshuar: 'green', anuluar: 'neutral' }[fine.statusi]}>
                {fine.vendim_id || !director ? t('work.decision.state', { state: t(`fineDecision.status.${fine.statusi}`) }) : t('work.decision.inProgress')}
              </Pill>
            </span>
          )}
          {director && row.status_rastit && <Pill tone={statusTone('kerkesa', row.status_rastit)}>{statusLabel(t, row.status_rastit)}</Pill>}
        </span>
        <span className="truncate text-meta text-ink-2">
          {[row.subjekti || '—', row.kategoria ? subcategoryLabel(t, row.kategoria) : null, row.inspektoret.join(', ') || null].filter(Boolean).join(' · ')}
        </span>
        <span className="text-caption text-ink-2">
          {row.status === 'perfunduar'
            ? t('procesverbalList.confirmedAt', { date: dateTime(row.perfunduar_at) })
            : t('procesverbalList.updatedAt', { date: dateTime(row.updated_at) })}
          {row.data_fillimit ? ` · ${shortDate(row.data_fillimit)}` : ''}
        </span>
      </Link>
      <span className="flex flex-wrap items-center gap-2" data-testid="veprimet">
        {row.status === 'draft' && (
          <Button size="sm" to={`/procesverbal/${row.id}`} data-testid="vazhdo">
            <FileText size={14} aria-hidden="true" />
            {t('work.procesverbal.continue')}
          </Button>
        )}
        {row.status === 'perfunduar' && director && (
          <Button size="sm" variant="secondary" to={`/procesverbal/${row.id}`} data-testid="shiko">
            <Eye size={14} aria-hidden="true" />
            {t('work.view')}
          </Button>
        )}
        {row.status === 'perfunduar' && <PdfActions path={pdfPath(row)} name={`${row.numri_serik}.pdf`} title={row.numri_serik} onError={onError} />}
        {!director && row.status === 'perfunduar' && fine && step !== 'inProgress' && (
          <GjeneroVendim procesverbalId={row.id} state={fine} canCreate articles={null} label={t('work.decision.create')} />
        )}
      </span>
    </ItemCard>
  )
}

export default function ProcesverbaletLista({ director = false }) {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const tab = director ? 'perfunduar' : params.get('tab') === 'perfunduar' ? 'perfunduar' : 'draft'
  const filters = readFilters(params)
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')
  const seq = useRef(0)

  const load = useCallback(() => {
    const mine = ++seq.current
    api
      .get('/procesverbalet')
      .then(({ data }) => mine === seq.current && setRows(data))
      .catch((err) => mine === seq.current && setError(errorMessage(err)))
  }, [])
  useEffect(() => load(), [load])
  useLive(load, 10000)

  const ofTab = (rows ?? []).filter((r) => r.status === tab)
  const shown = applyFilters(ofTab, filters, (r) => ({
    texts: [r.numri_serik, r.numri_gjurmimit, r.subjekti, ...r.inspektoret, r.kategoria ? subcategoryLabel(t, r.kategoria) : '', r.masa],
    inspectors: r.inspektoret,
    subcategory: r.kategoria,
    status: r.status_rastit,
    day: r.perfunduar_at ?? r.data_fillimit,
  }))
  const counts = { draft: (rows ?? []).filter((r) => r.status === 'draft').length, perfunduar: (rows ?? []).filter((r) => r.status === 'perfunduar').length }
  const selects = [
    ...(director ? [{ key: 'inspektori', label: t('work.filters.inspector'), options: choices(ofTab.map((r) => r.inspektoret)).map((n) => ({ value: n, label: n })) }] : []),
    { key: 'nenkategoria', label: t('work.filters.subcategory'), options: choices(ofTab.map((r) => r.kategoria)).map((s) => ({ value: s, label: subcategoryLabel(t, s) })) },
    { key: 'statusi', label: t('work.filters.caseStatus'), options: choices(ofTab.map((r) => r.status_rastit)).map((s) => ({ value: s, label: statusLabel(t, s) })) },
  ]
  const title = director ? t('work.procesverbals.doneTitle') : t('nav.procesverbals')

  return (
    <AppShell section={director ? 'nav.procesverbalsDone' : 'nav.procesverbals'} title={title} subtitle={director ? t('work.procesverbals.doneSubtitle') : t('work.procesverbals.subtitle')}>
      {error && <Alert onClose={() => setError('')}>{error}</Alert>}
      <div className="flex flex-wrap items-end justify-between gap-3">
        {!director && <ListTabs tabs={INSPECTOR_TABS} active={tab} counts={counts} label={(key) => t(`procesverbalList.tabs.${key}`)} />}
        <ListToolbar placeholder={t('procesverbalList.search')} selects={selects} dates={director} />
      </div>
      <section data-testid="procesverbalet" data-loaded={rows ? 'true' : 'false'} data-tab={tab} className="flex flex-col">
        {!rows && !error && <Card><Loading /></Card>}
        {rows && shown.length === 0 && (
          <Card>
            {hasFilters(filters)
              ? <EmptyState icon={FileText} title={t('common.noMatches')} hint={t('common.noMatchesHint')} testid="pa-rezultate" />
              : <EmptyState icon={FileText} title={director ? t('work.procesverbals.doneEmpty') : t(`procesverbalList.empty.${tab}`)} hint={director ? t('work.procesverbals.doneEmptyHint') : t('procesverbalList.emptyHint')} />}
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
