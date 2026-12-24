import { ArrowRight, FileText, Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Card, EmptyState, Input, Loading, Pill } from '../../components/ui'
import { dateTime } from '../../utils/date'
import { shortDate } from '../caktimi/helpers'
import { statusTone } from '../../labels'

/* "Procesverbalet": open drafts vs confirmed ones. An inspector sees their team's;
   the director sees all. */

const TABS = ['draft', 'perfunduar']

export default function Procesverbalet() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const tab = TABS.includes(params.get('tab')) ? params.get('tab') : 'draft'
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get('/procesverbalet')
      .then((response) => setRows(response.data))
      .catch((err) => setError(errorMessage(err)))
  }, [])

  const [query, setQuery] = useState('')
  const needle = query.trim().toLowerCase()
  const matches = (r) => !needle || [r.numri_serik, r.numri_gjurmimit, r.subjekti].some((v) => (v ?? '').toLowerCase().includes(needle))
  const shown = (rows ?? []).filter((r) => r.status === tab && matches(r))
  const count = (status) => (rows ?? []).filter((r) => r.status === status).length

  return (
    <AppShell section="nav.procesverbals" title={t('nav.procesverbals')} subtitle={t('procesverbalList.subtitle')}>
      {error && <Alert>{error}</Alert>}
      <div className="sticky top-14 z-10 -mx-1 flex flex-wrap items-center gap-3 bg-page px-1 py-1.5" data-testid="tabs">
      <div role="tablist" className="flex gap-1.5">
        {TABS.map((name) => (
          <button
            key={name}
            type="button"
            role="tab"
            aria-selected={tab === name}
            onClick={() => setParams({ tab: name })}
            data-tab={name}
            className={`rounded-pill px-4 py-2 text-meta font-semibold ${
              tab === name ? 'bg-primary text-white' : 'bg-surface text-ink-2 border border-line hover:bg-sunken'
            }`}
          >
            {t(`procesverbalList.tabs.${name}`)} ({count(name)})
          </button>
        ))}
      </div>
        <div className="relative w-full sm:ml-auto sm:w-[300px]">
          <Search size={15} className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-ink-2" aria-hidden="true" />
          <Input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t('procesverbalList.search')}
            aria-label={t('procesverbalList.search')}
            className="py-2.5 pl-9"
            data-testid="kerko"
          />
        </div>
      </div>
      <Card data-testid="procesverbalet">
        {!rows && !error && <Loading />}
        {rows && shown.length === 0 && (
          <EmptyState
            icon={FileText}
            title={needle ? t('common.noMatches') : t(`procesverbalList.empty.${tab}`)}
            hint={needle ? t('common.noMatchesHint') : t('procesverbalList.emptyHint')}
          />
        )}
        <ul className="flex flex-col">
          {shown.map((row) => (
            <li key={row.id} className="border-b border-line last:border-b-0" data-id={row.id}>
              <Link to={`/procesverbal/${row.id}`} className="flex items-center gap-3 py-3 hover:bg-sunken">
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="text-body font-semibold text-ink">
                    {row.numri_serik} · {row.numri_gjurmimit}
                  </span>
                  <span className="truncate text-caption text-ink-2">
                    {row.subjekti || '—'} · {shortDate(row.data_fillimit)} · {row.inspektoret.join(', ') || '—'}
                  </span>
                </span>
                <span className="hidden text-caption text-ink-2 sm:inline">
                  {row.status === 'perfunduar'
                    ? t('procesverbalList.confirmedAt', { date: dateTime(row.perfunduar_at) })
                    : t('procesverbalList.updatedAt', { date: dateTime(row.updated_at) })}
                </span>
                <Pill tone={statusTone('procesverbal', row.status)}>{t(`procesverbal.status.${row.status}`)}</Pill>
                <ArrowRight size={16} className="text-ink-3" />
              </Link>
            </li>
          ))}
        </ul>
      </Card>
    </AppShell>
  )
}
