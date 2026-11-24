import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { Alert, Button, Card, Pill } from '../../components/ui'
import { shortDate } from './helpers'

/* The director's / admin's dashboard card: open cases near their legal deadline and the
   overdue ones (GET /afatet/paralajmerime; "near" = AFAT_PARALAJMERIM_DITE days or fewer). */

function CaseList({ items, tone, testId }) {
  const { t } = useTranslation()
  return (
    <ul className="flex flex-col" data-testid={testId}>
      {items.map((item) => (
        <li key={item.id} className="flex flex-wrap items-center gap-2 border-b border-line py-2 last:border-b-0" data-id={item.id}>
          <span className="text-meta font-semibold text-ink">{item.numri_protokollit ?? item.numri_gjurmimit}</span>
          <span className="text-meta text-ink-2">{item.parashtruesi}</span>
          <div className="flex-1" />
          <span className="text-caption text-ink-2">{shortDate(item.afati_efektiv)}</span>
          <Pill tone={tone}>
            {item.dite_mbetur < 0 ? t('register.overdueBy', { count: -item.dite_mbetur }) : t('register.daysLeft', { count: item.dite_mbetur })}
          </Pill>
          <span className="w-full text-caption text-ink-2">
            {item.inspektori ? t('deadlines.inspector', { name: `${item.inspektori.emri} ${item.inspektori.mbiemri}` }) : t('deadlines.noInspector')}
          </span>
        </li>
      ))}
    </ul>
  )
}

export default function AfatetCard() {
  const { t } = useTranslation()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get('/afatet/paralajmerime')
      .then((response) => setData(response.data))
      .catch((err) => setError(errorMessage(err)))
  }, [])

  const empty = data && data.afer.length === 0 && data.kaluar.length === 0
  return (
    <Card data-testid="afatet">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-card-title font-bold text-ink">{t('deadlines.title')}</h2>
        <div className="flex-1" />
        <Button size="sm" variant="soft" to="/evidenca">
          {t('deadlines.openRegister')}
        </Button>
      </div>
      {error && <Alert>{error}</Alert>}
      {!data && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}
      {data && <p className="text-caption text-ink-2">{t('deadlines.threshold', { count: data.prag_dite })}</p>}
      {empty && <p className="text-body text-ink-2">{t('deadlines.none')}</p>}
      {data?.kaluar.length > 0 && (
        <div className="flex flex-col gap-1">
          <h3 className="text-meta font-bold text-danger">
            {t('deadlines.overdue')} ({data.kaluar.length})
          </h3>
          <CaseList items={data.kaluar} tone="red" testId="afatet-kaluar" />
        </div>
      )}
      {data?.afer.length > 0 && (
        <div className="flex flex-col gap-1">
          <h3 className="text-meta font-bold text-warning">
            {t('deadlines.near')} ({data.afer.length})
          </h3>
          <CaseList items={data.afer} tone="amber" testId="afatet-afer" />
        </div>
      )}
    </Card>
  )
}
