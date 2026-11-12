import { ArrowRight } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import { Alert, Card, Pill } from '../../components/ui'
import { statusLabel, subcategoryLabel } from '../../labels'
import { dateTime } from '../../utils/date'
import { STATUS_TONE } from './helpers'

/** Dashboard card: complaints waiting for the inspector's categorization. */
export default function PerKategorizim() {
  const { t } = useTranslation()
  const [items, setItems] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get('/kerkesa', { params: { status: 'e_re,per_caktim' } })
      .then((response) => setItems(response.data))
      .catch((err) => setError(errorMessage(err)))
  }, [])

  return (
    <Card>
      <div className="flex items-center gap-2">
        <h2 className="text-card-title font-bold text-ink">{t('pending.title')}</h2>
        <div className="flex-1" />
        {items && <Pill tone="teal">{items.length}</Pill>}
      </div>
      {error && <Alert>{error}</Alert>}
      {!items && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}
      {items?.length === 0 && <p className="text-body text-ink-2">{t('pending.empty')}</p>}
      {items?.length > 0 && (
        <ul className="flex flex-col" data-testid="kerkesa-per-kategorizim">
          {items.map((item) => {
            return (
              <li key={item.id} className="border-b border-line last:border-b-0">
                <Link to={`/kerkesat/${item.id}/kategorizim`} className="flex items-center gap-3 py-3 hover:bg-sunken">
                  <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                    <span className="text-body font-semibold text-ink">
                      {item.numri_gjurmimit} · {t(`types.${item.lloji}`)}
                    </span>
                    <span className="truncate text-caption text-ink-2">
                      {dateTime(item.created_at)}
                      {item.lokacioni ? ` · ${item.lokacioni}` : ''}
                      {item.kategoria ? ` · ${subcategoryLabel(t, item.kategoria)}` : ''}
                    </span>
                  </span>
                  <Pill tone={STATUS_TONE[item.status] ?? 'neutral'}>{statusLabel(t, item.status)}</Pill>
                  <ArrowRight size={16} className="text-ink-3" />
                </Link>
              </li>
            )
          })}
        </ul>
      )}
    </Card>
  )
}
