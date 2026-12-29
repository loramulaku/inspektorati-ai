import { ArrowRight, Gavel, Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Card, EmptyState, Input, ItemCard, Loading, Pill } from '../../components/ui'
import { docDate } from './tekst'
import { STATUS_TONE } from './helpers'

/* "Vendimet për gjobë" (STEP 35): the decisions the user may see — the team's for an inspector, all for
   the director and the admin. Personal numbers and VIN arrive masked (10065****29). */

export default function VendimetGjobe() {
  const { t } = useTranslation()
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')

  useEffect(() => {
    api
      .get('/vendimet-gjobe')
      .then((response) => setRows(response.data))
      .catch((err) => setError(errorMessage(err)))
  }, [])

  const needle = query.trim().toLowerCase()
  const shown = (rows ?? []).filter((r) => !needle || [r.numri, r.pala, r.numri_serik, r.numri_gjurmimit].some((v) => (v ?? '').toLowerCase().includes(needle)))

  return (
    <AppShell section="nav.fineDecisions" title={t('nav.fineDecisions')} subtitle={t('fineDecision.list.subtitle')}>
      {error && <Alert>{error}</Alert>}
      <div className="relative w-full sm:ml-auto sm:w-[300px]">
        <Search size={15} className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-ink-2" aria-hidden="true" />
        <Input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder={t('fineDecision.list.search')} aria-label={t('fineDecision.list.search')} className="py-2.5 pl-9" />
      </div>
      <section data-testid="vendimet-gjobe" className="flex flex-col">
        {!rows && !error && <Card><Loading /></Card>}
        {rows && shown.length === 0 && <Card><EmptyState icon={Gavel} title={needle ? t('common.noMatches') : t('fineDecision.list.empty')} hint={t('fineDecision.list.emptyHint')} /></Card>}
        <ul className="flex flex-col gap-2.5">
          {shown.map((row) => (
            <ItemCard as="li" key={row.id} data-id={row.id}>
              <Link to={`/vendim-gjobe/${row.id}`} className="flex items-center gap-3 rounded-card px-4 py-3">
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="text-body font-semibold text-ink">
                    {row.numri ?? t('fineDecision.status.draft')} · {row.pala ?? '—'} · {row.shuma ? `${row.shuma} €` : '—'}
                  </span>
                  <span className="truncate text-caption text-ink-2" data-testid="rreshti-detaje">
                    {row.numri_serik} · {row.numri_gjurmimit} · {t(`fineDecision.scenarioShort.${row.skenari}`)}
                    {row.nr_personal && ` · ${t('fineDecision.fields.pala.nr_personal')} ${row.nr_personal}`}
                    {row.vin && ` · VIN ${row.vin}`}
                    {row.data_vendimit && ` · ${docDate(row.data_vendimit)}`}
                  </span>
                </span>
                {row.paguar_data && <Pill tone="green">{t('fineDecision.list.paid')}</Pill>}
                <Pill tone={STATUS_TONE[row.statusi]}>{t(`fineDecision.status.${row.statusi}`)}</Pill>
                <ArrowRight size={16} className="text-ink-3" />
              </Link>
            </ItemCard>
          ))}
        </ul>
      </section>
    </AppShell>
  )
}
