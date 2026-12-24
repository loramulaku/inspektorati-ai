import { Check, UserRound } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Alert, Button, Card, EmptyState, Pill } from '../../components/ui'
import { subcategoryLabel } from '../../labels'
import { dateTime } from '../../utils/date'
import { URGJENCA } from '../kategorizim/helpers'
import CaseActions, { InspectorPicker } from './CaseActions'
import Ekipi from './Ekipi'
import { fullName } from './helpers'
import { useToast } from '../../components/Toast'

/* "Caktimi i rasteve" (director). Tabs:
   - Për caktim: round-robin PROPOSES the next inspector; nothing is assigned until
     the director clicks "Konfirmo" or picks someone else ("Zgjidh tjetër").
   - Të caktuara: assigned cases — the team (add / remove inspectors), "Ricakto", "Anulo rastin".
   - Kërkesa për anulim: inspectors' requests — "Konfirmo anulimin" / "Refuzo". */

const TABS = ['waiting', 'assigned', 'requests']
const TAB_LABEL = { waiting: 'assignment.tabWaiting', assigned: 'assignment.tabAssigned', requests: 'assignment.tabRequests' }

function CaseHeader({ item }) {
  const { t } = useTranslation()
  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-card-title font-bold text-ink">
          {item.numri_gjurmimit} · {t(`types.${item.lloji}`)}
        </span>
        <div className="flex-1" />
        {item.kategoria ? (
          <Pill tone="teal">{subcategoryLabel(t, item.kategoria)}</Pill>
        ) : (
          <Pill tone="amber">
            {item.ai_ne_pritje ? t('assignment.aiPending') : item.ai_deshtoi ? t('assignment.aiFailed') : t('assignment.noSubcategory')}
          </Pill>
        )}
        {item.besueshmeri_e_ulet && <Pill tone="amber">{t('assignment.lowConfidence')}</Pill>}
        {item.urgjenca && <Pill tone={URGJENCA[item.urgjenca]?.tone ?? 'neutral'}>{t(`urgency.${item.urgjenca}`)}</Pill>}
      </div>
      <div className="flex flex-col gap-1">
        <span className="text-eyebrow font-semibold text-ink-2 uppercase">
          {item.permbledhja ? t('assignment.summary') : t('assignment.citizenText')}
        </span>
        <p className="rounded-btn-lg bg-quote px-4 py-3 text-body text-ink">“{item.permbledhja || item.teksti}”</p>
      </div>
      <p className="text-caption text-ink-2">
        {t('assignment.submitted', { date: dateTime(item.created_at) })}
        {item.lokacioni ? ` · ${item.lokacioni}` : ''} ·{' '}
        <Link to={`/kerkesat/${item.id}/kategorizim`} className="font-semibold text-primary hover:underline">
          {t('assignment.open')}
        </Link>
      </p>
    </>
  )
}

function QueueCard({ item, proposed, available, busy, onAssign }) {
  const { t } = useTranslation()
  const [choosing, setChoosing] = useState(false)
  return (
    <Card data-testid="kerkesa-caktim" data-id={item.id}>
      <CaseHeader item={item} />
      <div className="h-px bg-line" />
      <div className="flex flex-wrap items-center gap-3">
        <span className="flex items-center gap-2 text-body text-ink" data-testid="propozuar">
          <UserRound size={16} className="text-primary" />
          <span className="text-ink-2">{t('assignment.proposed')}</span>
          <span className="font-semibold">{proposed ? fullName(proposed) : t('assignment.noProposal')}</span>
        </span>
        <div className="flex-1" />
        <Button size="sm" disabled={!proposed || busy} onClick={() => onAssign(item, proposed)}>
          <Check size={14} strokeWidth={2.5} /> {t('assignment.confirm')}
        </Button>
        <Button size="sm" variant="secondary" disabled={available.length === 0 || busy} onClick={() => setChoosing((v) => !v)}>
          {t('assignment.chooseOther')}
        </Button>
      </div>
      {choosing && (
        <InspectorPicker
          options={available}
          proposed={proposed}
          busy={busy}
          confirmLabel={t('assignment.assign')}
          onPick={(inspector) => onAssign(item, inspector)}
          onCancel={() => setChoosing(false)}
        />
      )}
    </Card>
  )
}

function AssignedCard({ item, available, onChanged }) {
  const { t } = useTranslation()
  return (
    <Card data-testid="rast-caktuar" data-id={item.id}>
      <CaseHeader item={item} />
      <div className="h-px bg-line" />
      <p className="flex items-center gap-2 text-body text-ink">
        <UserRound size={16} className="text-primary" />
        <span className="text-ink-2">{t('assignment.assignedTo')}</span>
        <span className="font-semibold" data-testid="inspektori">{fullName(item.inspektori)}</span>
        <span className="text-caption text-ink-2">· {t('assignment.assignedAt', { date: dateTime(item.caktuar_at) })}</span>
      </p>
      <Ekipi rast={item} editable onChanged={onChanged} />
      <CaseActions rast={item} role="drejtor" available={available} onChanged={onChanged} />
    </Card>
  )
}

export default function Caktimi() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const tab = TABS.includes(params.get('tab')) ? params.get('tab') : 'waiting'
  const setTab = (name) => setParams({ tab: name })
  const [queue, setQueue] = useState(null)
  const [assigned, setAssigned] = useState([])
  const [error, setError] = useState('')
  const toast = useToast()
  const [busy, setBusy] = useState(false)

  const load = useCallback(
    () =>
      Promise.all([api.get('/kerkesa/per-caktim'), api.get('/kerkesa/te-caktuara')])
        .then(([q, a]) => {
          setQueue(q.data)
          setAssigned(a.data)
        })
        .catch((err) => setError(errorMessage(err))),
    [],
  )

  useEffect(() => {
    load()
  }, [load])

  async function assign(item, inspector) {
    setError('')
    setBusy(true)
    try {
      await api.post(`/kerkesa/${item.id}/cakto`, { inspektori_id: inspector.id })
      toast(t('assignment.assigned', { numri: item.numri_gjurmimit, name: fullName(inspector) }))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      await load()
      setBusy(false)
    }
  }

  async function changed(message) {
    setError('')
    toast(message)
    await load()
  }

  const waiting = queue?.kerkesat ?? []
  const requests = assigned.filter((k) => k.anulim_kerkuar)
  const counts = { waiting: waiting.length, assigned: assigned.length, requests: requests.length }
  const available = queue?.te_lire ?? []

  return (
    <AppShell section="nav.assignment" title={t('assignment.title')} subtitle={queue ? t('assignment.subtitle', { count: waiting.length }) : ''}>
      <div role="tablist" className="sticky top-14 z-10 -mx-1 flex gap-1.5 border-b border-line bg-page px-1 pt-1" data-testid="tabs">
        {TABS.map((name) => (
          <button
            key={name}
            type="button"
            role="tab"
            aria-selected={tab === name}
            data-tab={name}
            onClick={() => setTab(name)}
            className={`-mb-px flex items-center gap-2 border-b-2 px-3 py-2.5 text-body font-semibold ${
              tab === name ? 'border-primary text-primary' : 'border-transparent text-ink-2 hover:text-ink'
            }`}
          >
            {t(TAB_LABEL[name])}
            <span className={`rounded-pill px-2 py-0.5 text-caption ${name === 'requests' && counts.requests ? 'bg-warning-bg text-warning' : 'bg-neutral-tint text-ink-2'}`}>
              {counts[name]}
            </span>
          </button>
        ))}
      </div>

      {error && <Alert>{error}</Alert>}
      {!queue && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}

      {queue && tab === 'waiting' && (
        <>
          <p className="text-meta text-ink-2">{t('assignment.intro')}</p>
          {!queue.propozuar && (
            <div data-testid="pa-inspektor">
              <Alert tone="amber">{t('assignment.noInspector')}</Alert>
            </div>
          )}
          {waiting.length === 0 && (
            <Card>
              <EmptyState title={t('assignment.empty')} hint={t('assignment.emptyHint')} />
            </Card>
          )}
          {waiting.map((item) => (
            <QueueCard key={item.id} item={item} proposed={queue.propozuar} available={available} busy={busy} onAssign={assign} />
          ))}
        </>
      )}

      {queue && tab !== 'waiting' && (
        <>
          {(tab === 'assigned' ? assigned : requests).length === 0 && (
            <Card>
              <p className="text-body text-ink-2">{tab === 'assigned' ? t('assignment.noAssigned') : t('assignment.noRequests')}</p>
            </Card>
          )}
          {(tab === 'assigned' ? assigned : requests).map((item) => (
            <AssignedCard key={item.id} item={item} available={available} onChanged={changed} />
          ))}
        </>
      )}
    </AppShell>
  )
}
