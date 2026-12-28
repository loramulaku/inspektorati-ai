import { ArrowRight, Briefcase } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { api, errorMessage } from '../api/client'
import { Alert, Card, EmptyState, Loading, Pill } from '../components/ui'
import useLive from '../utils/useLive'
import { ProcesverbalButton, RequestRow } from './puna/KerkesatEMia'
import NenetDialog from './puna/NenetDialog'

/** STEP 40: the procesverbal button of a request (the case page's steps use it too). */
export const ProcesverbalAction = ProcesverbalButton

/** The inspector's dashboard card: the same rows and buttons as "Kërkesat e mia" (STEP 40), the active
    requests first and the cancelled ones marked "Anuluar"; refreshed while open. */
export default function RastetEMia() {
  const { t } = useTranslation()
  const [lists, setLists] = useState(null)
  const [error, setError] = useState('')
  const [articlesFor, setArticlesFor] = useState(null)
  const seq = useRef(0)

  const load = useCallback(() => {
    const mine = ++seq.current
    Promise.all([api.get('/kerkesa/te-miat'), api.get('/kerkesa/anuluara')])
      .then(([active, cancelled]) => mine === seq.current && setLists({ active: active.data, cancelled: cancelled.data }))
      .catch((err) => mine === seq.current && setError(errorMessage(err)))
  }, [])
  useEffect(() => load(), [load])
  useLive(load)

  const active = lists?.active ?? null
  const cancelled = lists?.cancelled ?? []
  return (
    <Card data-testid="rastet-e-mia">
      <div className="flex items-center gap-2">
        <h2 className="text-card-title font-bold text-ink">{t('work.requests.title')}</h2>
        {active && <Pill tone="teal">{active.length}</Pill>}
        <div className="flex-1" />
        <Link to="/inspektor/kerkesat" className="inline-flex items-center gap-1 text-meta font-semibold text-primary hover:underline" data-testid="te-gjitha-kerkesat">
          {t('work.requests.openAll')}
          <ArrowRight size={14} aria-hidden="true" />
        </Link>
      </div>
      {error && <Alert>{error}</Alert>}
      {!active && !error && <Loading />}
      {active?.length === 0 && <EmptyState icon={Briefcase} title={t('work.requests.empty.aktive')} hint={t('work.requests.emptyHint.aktive')} />}
      {active?.length > 0 && (
        <ul className="flex flex-col" data-testid="aktive">
          {active.map((item) => (
            <RequestRow key={item.id} item={item} onFindArticles={setArticlesFor} onError={setError} />
          ))}
        </ul>
      )}
      {cancelled.length > 0 && (
        <>
          <span className="text-eyebrow font-semibold text-ink-2 uppercase">{t('myCases.cancelled')}</span>
          <ul className="flex flex-col" data-testid="anuluara">
            {cancelled.map((item) => (
              <RequestRow key={item.id} item={item} onFindArticles={setArticlesFor} onError={setError} />
            ))}
          </ul>
        </>
      )}
      {articlesFor && <NenetDialog kerkesaId={articlesFor.id} onClose={() => setArticlesFor(null)} onSaved={load} />}
    </Card>
  )
}
