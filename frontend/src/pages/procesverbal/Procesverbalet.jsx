import { ArrowRight } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Card, Pill } from '../../components/ui'
import { dateTime } from '../../utils/date'
import { shortDate } from '../caktimi/helpers'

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

  const shown = (rows ?? []).filter((r) => r.status === tab)
  const count = (status) => (rows ?? []).filter((r) => r.status === status).length

  return (
    <AppShell title={t('nav.procesverbals')} subtitle={t('procesverbalList.subtitle')}>
      {error && <Alert>{error}</Alert>}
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
              tab === name ? 'bg-primary text-white' : 'bg-white text-ink-2 border border-line hover:bg-sunken'
            }`}
          >
            {t(`procesverbalList.tabs.${name}`)} ({count(name)})
          </button>
        ))}
      </div>
      <Card data-testid="procesverbalet">
        {!rows && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}
        {rows && shown.length === 0 && <p className="text-body text-ink-2">{t(`procesverbalList.empty.${tab}`)}</p>}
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
                <Pill tone={row.status === 'draft' ? 'amber' : 'green'}>{t(`procesverbal.status.${row.status}`)}</Pill>
                <ArrowRight size={16} className="text-ink-3" />
              </Link>
            </li>
          ))}
        </ul>
      </Card>
    </AppShell>
  )
}
