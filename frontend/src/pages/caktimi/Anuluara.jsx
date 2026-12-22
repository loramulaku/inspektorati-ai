import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { TABLE } from '../../components/table'
import { Alert, Card } from '../../components/ui'
import { CancelledTable } from './CaseActions'

/* "Rastet e anuluara" (director): reason, who cancelled, when, the original inspector. */
export default function Anuluara() {
  const { t } = useTranslation()
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get('/kerkesa/anuluara')
      .then((response) => setRows(response.data))
      .catch((err) => setError(errorMessage(err)))
  }, [])

  return (
    <AppShell section="nav.cancelled" title={t('cancelled.title')} subtitle={t('cancelled.subtitle')}>
      {error && <Alert>{error}</Alert>}
      <Card className={rows?.length ? TABLE.card : ''}>
        {!rows && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}
        {rows && <CancelledTable rows={rows} />}
      </Card>
    </AppShell>
  )
}
