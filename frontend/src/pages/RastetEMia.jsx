import { ArrowRight, Briefcase, FileText } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import { api, errorMessage } from '../api/client'
import { Alert, Button, Card, EmptyState, Loading, Pill } from '../components/ui'
import { statusLabel, statusTone, subcategoryLabel } from '../labels'
import { dateTime } from '../utils/date'

/** "Krijo procesverbal" (an assigned case without one) or "Hap procesverbalin". */
export function ProcesverbalAction({ item, onError }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  if (item.procesverbal_id) {
    return (
      <Button size="sm" variant="soft" to={`/procesverbal/${item.procesverbal_id}`} data-testid="hap-procesverbal">
        <FileText size={14} aria-hidden="true" />
        {t('procesverbal.open')}
      </Button>
    )
  }
  if (item.status !== 'caktuar') return null
  async function create() {
    setBusy(true)
    try {
      const { data } = await api.post(`/kerkesa/${item.id}/procesverbal`)
      navigate(`/procesverbal/${data.id}`)
    } catch (err) {
      const existing = err.response?.data?.procesverbal_id
      if (existing) navigate(`/procesverbal/${existing}`)
      else onError(errorMessage(err))
      setBusy(false)
    }
  }
  return (
    <Button size="sm" variant="soft" onClick={create} disabled={busy} data-testid="krijo-procesverbal">
      <FileText size={14} aria-hidden="true" />
      {busy ? t('common.saving') : t('procesverbal.create')}
    </Button>
  )
}

function CaseRow({ item, onError }) {
  const { t } = useTranslation()
  return (
    // STEP 37: on a narrow card (a tablet) the button drops under the case, on a phone the badges under its number
    <li className="flex flex-wrap items-center gap-x-3 border-b border-line last:border-b-0" data-id={item.id}>
      <Link to={`/kerkesat/${item.id}/kategorizim`}
        className="flex min-w-0 flex-[1_1_20rem] flex-wrap items-center gap-x-3 gap-y-1 py-3 hover:bg-sunken">
        <span className="flex min-w-[9rem] flex-1 flex-col gap-0.5">
          <span className="text-body font-semibold text-ink">
            {item.numri_gjurmimit} · {t(`types.${item.lloji}`)}
          </span>
          <span className="truncate text-caption text-ink-2">
            {dateTime(item.caktuar_at || item.created_at)}
            {item.kategoria ? ` · ${subcategoryLabel(t, item.kategoria)}` : ''}
          </span>
        </span>
        {item.anulim_kerkuar && <Pill tone="amber">{t('cancellation.requested')}</Pill>}
        <Pill tone={statusTone('kerkesa', item.status)}>{statusLabel(t, item.status)}</Pill>
        <ArrowRight size={16} className="text-ink-3" />
      </Link>
      {onError && <span className="py-2 empty:hidden"><ProcesverbalAction item={item} onError={onError} /></span>}
    </li>
  )
}

/** Inspector's dashboard card: their active cases, and their cancelled ones marked "Anuluar". */
export default function RastetEMia() {
  const { t } = useTranslation()
  const [active, setActive] = useState(null)
  const [cancelled, setCancelled] = useState([])
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([api.get('/kerkesa/te-miat'), api.get('/kerkesa/anuluara')])
      .then(([mine, gone]) => {
        setActive(mine.data)
        setCancelled(gone.data)
      })
      .catch((err) => setError(errorMessage(err)))
  }, [])

  return (
    <Card data-testid="rastet-e-mia">
      <div className="flex items-center gap-2">
        <h2 className="text-card-title font-bold text-ink">{t('myCases.title')}</h2>
        <div className="flex-1" />
        {active && <Pill tone="teal">{active.length}</Pill>}
      </div>
      {error && <Alert>{error}</Alert>}
      {!active && !error && <Loading />}
      {active?.length === 0 && <EmptyState icon={Briefcase} title={t('myCases.empty')} hint={t('myCases.emptyHint')} />}
      {active?.length > 0 && (
        <ul className="flex flex-col" data-testid="aktive">
          {active.map((item) => (
            <CaseRow key={item.id} item={item} onError={setError} />
          ))}
        </ul>
      )}
      {cancelled.length > 0 && (
        <>
          <span className="text-eyebrow font-semibold text-ink-2 uppercase">{t('myCases.cancelled')}</span>
          <ul className="flex flex-col" data-testid="anuluara">
            {cancelled.map((item) => (
              <CaseRow key={item.id} item={item} />
            ))}
          </ul>
        </>
      )}
    </Card>
  )
}
