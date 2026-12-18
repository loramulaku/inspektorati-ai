import { Bell } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../api/client'
import { Alert, Card, EmptyState, Loading, Pill } from '../components/ui'
import { dateTime } from '../utils/date'

/** Dashboard card: the user's latest in-app notifications (GET /njoftimet). */
export default function Njoftimet() {
  const { t } = useTranslation()
  const [items, setItems] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .get('/njoftimet')
      .then((response) => setItems(response.data))
      .catch((err) => setError(errorMessage(err)))
  }, [])

  // a known code is translated; anything else is shown as the server wrote it
  const text = (n) => {
    if (!n.kodi) return n.teksti
    const params = n.parametrat ?? {}
    // a work report (STEP 30): its type in the chosen language
    const kind = params.lloji ? { llojiEmri: t(`reports.kindShort.${params.lloji}`) } : {}
    return t(`notifications.${n.kodi}`, { numri: n.numri_gjurmimit, ...params, ...kind })
  }

  return (
    <Card data-testid="njoftimet">
      <h2 className="text-card-title font-bold text-ink">{t('notifications.title')}</h2>
      {error && <Alert>{error}</Alert>}
      {!items && !error && <Loading />}
      {items?.length === 0 && <EmptyState icon={Bell} title={t('notifications.empty')} hint={t('notifications.emptyHint')} />}
      {items?.length > 0 && (
        <ul className="flex flex-col">
          {items.map((n) => (
            <li key={n.id} className="flex items-start gap-3 border-b border-line py-2.5 last:border-b-0">
              <span className={`mt-1.5 h-[7px] w-[7px] shrink-0 rounded-full ${n.lexuar ? 'bg-line-strong' : 'bg-primary'}`} />
              <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="text-body text-ink">{text(n)}</span>
                {n.shenim && <span className="text-meta text-ink-2">“{n.shenim}”</span>}
                <span className="text-caption text-ink-2">{dateTime(n.created_at)}</span>
              </span>
              {!n.lexuar && <Pill tone="teal">{t('notifications.unread')}</Pill>}
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
