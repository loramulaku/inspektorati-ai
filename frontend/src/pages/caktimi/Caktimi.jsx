import { CalendarClock, Check, FolderOpen, UserRound, Undo2 } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router-dom'
import useLive from '../../utils/useLive'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import SearchBox from '../../components/SearchBox'
import { Alert, Button, Card, EmptyState, ItemCard, Pill, ReasonDialog } from '../../components/ui'
import { EscalationBadge } from '../kategorizim/Kompetenca'
import { subcategoryLabel } from '../../labels'
import { dateTime } from '../../utils/date'
import { withQuery } from '../../utils/search'
import { deadlineTone } from '../evidenca/helpers'
import { URGJENCA } from '../kategorizim/helpers'
import CaseActions, { InspectorPicker } from './CaseActions'
import Ekipi from './Ekipi'
import { fullName, shortDate } from './helpers'
import { useToast } from '../../components/Toast'

/* "Caktimi i rasteve" (director), STEP 39: five tabs, every case in exactly ONE of them (the server decides,
   GET /kerkesa/caktimi — backend/app/services/caktimi_lista.py):
   - Për caktim: round-robin PROPOSES the next inspector; nothing is assigned until the director clicks
     "Konfirmo" or picks someone else. Also an assigned case whose inspector is on leave today (nothing started).
   - Të caktuara: every open assigned case, from "caktuar" to the measures — inspector(s), date, deadline;
     the team, "Ricakto", "Kthe në pritje", "Anulo rastin".
   - Kërkesa për anulim: inspectors' requests — "Konfirmo anulimin" / "Refuzo".
   - Të anuluara, Të mbyllura.
   The counts and the list follow every change at once (after an action) and within seconds when someone else
   changes them (another director's browser): the page asks again every few seconds while it is visible and
   whenever it gets the focus back. The search (?q=) is done on the server; it keeps the tab, and the tab keeps it. */

const TABS = ['waiting', 'assigned', 'requests', 'cancelled', 'closed']
const TAB_LABEL = {
  waiting: 'assignment.tabWaiting',
  assigned: 'assignment.tabAssigned',
  requests: 'assignment.tabRequests',
  cancelled: 'assignment.tabCancelled',
  closed: 'assignment.tabClosed',
}
const EMPTY = { waiting: 'assignment.empty', assigned: 'assignment.noAssigned', requests: 'assignment.noRequests', cancelled: 'assignment.noCancelled', closed: 'assignment.noClosed' }
export const REFRESH_MS = 5000

/** STEP 42: "Hap kërkesën" — a clear button, always the last thing on the card's first line (top right), one
    tab stop with a name that says which request it opens. */
function OpenRequest({ item }) {
  const { t } = useTranslation()
  return (
    <Button
      size="sm"
      to={`/kerkesat/${item.id}/kategorizim`}
      aria-label={t('assignment.openLabel', { numri: item.numri_gjurmimit })}
      className="focus-visible:ring-[3px] focus-visible:ring-primary/40 focus-visible:outline-none"
      data-testid="hap-kerkesen"
    >
      <FolderOpen size={15} aria-hidden="true" />
      {t('assignment.open')}
    </Button>
  )
}

function CaseHeader({ item }) {
  const { t } = useTranslation()
  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-card-title font-bold text-ink" data-testid="numri">
          {item.numri_gjurmimit} · {t(`types.${item.lloji}`)}
        </span>
        {!['per_caktim', 'caktuar'].includes(item.status) && <Pill tone={item.status === 'anuluar' ? 'red' : 'neutral'}>{t(`status.${item.status}`)}</Pill>}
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
        <OpenRequest item={item} />
      </div>
      <div className="flex flex-col gap-1">
        <span className="text-eyebrow font-semibold text-ink-2 uppercase">
          {item.permbledhja ? t('assignment.summary') : t('assignment.citizenText')}
        </span>
        <p className="rounded-btn-lg bg-quote px-4 py-3 text-body text-ink">“{item.permbledhja || item.teksti}”</p>
      </div>
      <p className="text-caption text-ink-2">
        {t('assignment.submitted', { date: dateTime(item.created_at) })}
        {item.numri_protokollit ? ` · ${t('assignment.protocol', { numri: item.numri_protokollit })}` : ''}
        {item.aplikuesi ? ` · ${t('assignment.applicant', { name: item.aplikuesi })}` : ''}
        {item.lokacioni ? ` · ${item.lokacioni}` : ''}
      </p>
    </>
  )
}

/** The legal deadline: the date, and how many days are left (amber near it, red past it). */
function Deadline({ afati }) {
  const { t } = useTranslation()
  if (!afati) return null
  const tone = deadlineTone(afati.gjendja_afatit)
  return (
    <span className="flex items-center gap-1.5 text-caption text-ink-2" data-testid="afati">
      <CalendarClock size={14} aria-hidden />
      {t('assignment.deadline', { date: shortDate(afati.afati_efektiv) })}
      {afati.dite_mbetur !== null && afati.dite_mbetur !== undefined && (
        <Pill tone={tone ?? 'neutral'}>
          {afati.dite_mbetur < 0 ? t('register.overdueBy', { count: -afati.dite_mbetur }) : t('register.daysLeft', { count: afati.dite_mbetur })}
        </Pill>
      )}
    </span>
  )
}

/** Who has the case (the whole team), since when, and the deadline. */
function Assignee({ item }) {
  const { t } = useTranslation()
  const team = item.ekipi?.length ? item.ekipi : item.inspektori ? [{ ...item.inspektori, kryesor: true }] : []
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-body text-ink">
      <span className="flex items-center gap-2">
        <UserRound size={16} className="text-primary" />
        <span className="text-ink-2">{t('assignment.assignedTo')}</span>
        <span className="font-semibold" data-testid="inspektori">
          {team.length ? team.map((m) => fullName(m)).join(', ') : t('cancellation.noInspector')}
        </span>
        {item.ne_pushim && <Pill tone="amber">{t('assignment.onLeaveShort')}</Pill>}
      </span>
      {item.caktuar_at && <span className="text-caption text-ink-2" data-testid="caktuar-me">{t('assignment.assignedAt', { date: dateTime(item.caktuar_at) })}</span>}
      <Deadline afati={item.afati} />
    </div>
  )
}

function QueueCard({ item, proposed, available, busy, onAssign }) {
  const { t } = useTranslation()
  const [choosing, setChoosing] = useState(false)
  const stranded = item.status === 'caktuar' // its inspector is on leave: assign someone else
  const suggestion = proposed && proposed.id !== item.inspektori?.id ? proposed : null
  const others = stranded ? available.filter((i) => i.id !== item.inspektori?.id) : available
  return (
    <ItemCard className="flex flex-col gap-3 px-5 py-4" data-testid="kerkesa-caktim" data-id={item.id}>
      <CaseHeader item={item} />
      {stranded && (
        <div data-testid="ne-pushim">
          <Alert tone="amber">{t('assignment.onLeave', { name: fullName(item.inspektori) })}</Alert>
        </div>
      )}
      <div className="h-px bg-line" />
      {!item.gati ? (
        <p className="text-meta text-ink-2" data-testid="pa-gati">{t('assignment.aiNotReady')}</p>
      ) : (
        <div className="flex flex-wrap items-center gap-3">
          <span className="flex items-center gap-2 text-body text-ink" data-testid="propozuar">
            <UserRound size={16} className="text-primary" />
            <span className="text-ink-2">{t('assignment.proposed')}</span>
            <span className="font-semibold">{suggestion ? fullName(suggestion) : t('assignment.noProposal')}</span>
          </span>
          <Deadline afati={item.afati} />
          <div className="flex-1" />
          <Button size="sm" disabled={!suggestion || busy} onClick={() => onAssign(item, suggestion)}>
            <Check size={14} strokeWidth={2.5} /> {t('assignment.confirm')}
          </Button>
          <Button size="sm" variant="secondary" disabled={others.length === 0 || busy} onClick={() => setChoosing((v) => !v)}>
            {t('assignment.chooseOther')}
          </Button>
        </div>
      )}
      {choosing && (
        <InspectorPicker
          options={others}
          proposed={suggestion}
          busy={busy}
          confirmLabel={t('assignment.assign')}
          onPick={(inspector) => onAssign(item, inspector)}
          onCancel={() => setChoosing(false)}
        />
      )}
    </ItemCard>
  )
}

/** "Kthe në pritje": the case goes back to the queue (assigned, no procesverbal started). */
function Unassign({ item, onChanged }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function confirm(arsyeja) {
    setBusy(true)
    setError('')
    try {
      await api.post(`/kerkesa/${item.id}/hiq-caktimin`, { arsyeja: arsyeja || null })
      setOpen(false)
      onChanged(t('assignment.unassigned', { numri: item.numri_gjurmimit }))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <Button size="sm" variant="secondary" onClick={() => setOpen(true)} data-testid="kthe-ne-pritje">
        <Undo2 size={14} /> {t('assignment.unassign')}
      </Button>
      {open && (
        <ReasonDialog
          title={t('assignment.unassignTitle', { numri: item.numri_gjurmimit })}
          hint={t('assignment.unassignHint')}
          label={t('assignment.unassignReason')}
          required={false}
          confirmLabel={t('assignment.unassign')}
          busy={busy}
          error={error}
          onConfirm={confirm}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  )
}

function AssignedCard({ item, available, onChanged }) {
  return (
    <ItemCard className="flex flex-col gap-3 px-5 py-4" data-testid="rast-caktuar" data-id={item.id} data-status={item.status}>
      <CaseHeader item={item} />
      <div className="h-px bg-line" />
      <Assignee item={item} />
      <EscalationBadge item={item} />
      <Ekipi rast={item} editable={item.status === 'caktuar' && !item.anulim_kerkuar} onChanged={onChanged} />
      <div className="flex flex-wrap items-start gap-2">
        <div className="min-w-0 flex-1">
          <CaseActions rast={item} role="drejtor" available={available} onChanged={onChanged} />
        </div>
        {item.mund_hiqet && !item.anulim_kerkuar && <Unassign item={item} onChanged={onChanged} />}
      </div>
    </ItemCard>
  )
}

function ClosedCard({ item }) {
  const { t } = useTranslation()
  return (
    <ItemCard className="flex flex-col gap-3 px-5 py-4" data-testid="rast-mbyllur" data-id={item.id} data-status={item.status}>
      <CaseHeader item={item} />
      <div className="h-px bg-line" />
      <p className="flex flex-wrap items-center gap-2 text-body text-ink">
        <UserRound size={16} className="text-primary" />
        <span className="text-ink-2">{t('cancellation.inspector')}:</span>
        <span className="font-semibold" data-testid="inspektori">{item.inspektori ? fullName(item.inspektori) : t('cancellation.noInspector')}</span>
      </p>
      {item.anulimi ? (
        <p className="text-meta text-ink" data-testid="anulimi">
          {t('cancellation.banner', { date: dateTime(item.anulimi.at), name: fullName(item.anulimi.nga), reason: item.anulimi.arsyeja })}
        </p>
      ) : (
        item.data_perfundimit && <p className="text-meta text-ink-2">{t('assignment.closedOn', { date: shortDate(item.data_perfundimit) })}</p>
      )}
    </ItemCard>
  )
}

export default function Caktimi() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const tab = TABS.includes(params.get('tab')) ? params.get('tab') : 'waiting'
  const q = params.get('q') ?? ''
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [waitingTotal, setWaitingTotal] = useState(null)
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const seq = useRef(0)

  const setTab = (name) => {
    const next = new URLSearchParams(params)
    next.set('tab', name) // the search stays
    setParams(next)
  }
  const search = (text) => setParams(withQuery(params, text), { replace: true })

  // the newest answer wins: an older one arriving late (a slow poll) is dropped
  const load = useCallback(() => {
    const mine = ++seq.current
    return api
      .get('/kerkesa/caktimi', { params: { tab, q } })
      .then(({ data: body }) => {
        if (mine !== seq.current) return
        setData(body)
        setError('')
        if (!body.q) setWaitingTotal(body.numrat.waiting)
      })
      .catch((err) => {
        if (mine === seq.current) setError(errorMessage(err))
      })
  }, [tab, q])

  useEffect(() => {
    load()
  }, [load])
  useLive(load, REFRESH_MS)

  async function assign(item, inspector) {
    setError('')
    setBusy(true)
    try {
      await api.post(`/kerkesa/${item.id}/cakto`, { inspektori_id: inspector.id })
      toast(t(item.inspektori ? 'assignment.reassigned' : 'assignment.assigned', { numri: item.numri_gjurmimit, name: fullName(inspector) }))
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

  const current = data && data.tab === tab ? data : null
  const rows = current?.rastet ?? []
  const counts = data?.numrat ?? {}
  const available = data?.te_lire ?? []

  return (
    <AppShell
      section="nav.assignment"
      title={t('assignment.title')}
      subtitle={waitingTotal !== null ? t('assignment.subtitle', { count: waitingTotal }) : ''}
    >
      <div role="tablist" className="sticky top-14 z-10 -mx-1 flex gap-1.5 overflow-x-auto border-b border-line bg-page px-1 pt-1" data-testid="tabs">
        {TABS.map((name) => (
          <button
            key={name}
            type="button"
            role="tab"
            aria-selected={tab === name}
            data-tab={name}
            onClick={() => setTab(name)}
            className={`-mb-px flex shrink-0 items-center gap-2 border-b-2 px-3 py-2.5 text-body font-semibold whitespace-nowrap ${
              tab === name ? 'border-primary text-primary' : 'border-transparent text-ink-2 hover:text-ink'
            }`}
          >
            {t(TAB_LABEL[name])}
            <span
              data-testid={`numri-${name}`}
              className={`rounded-pill px-2 py-0.5 text-caption ${name === 'requests' && counts.requests ? 'bg-warning-bg text-warning' : 'bg-neutral-tint text-ink-2'}`}
            >
              {counts[name] ?? '…'}
            </span>
          </button>
        ))}
      </div>

      <SearchBox value={q} onSearch={search} placeholder={t('assignment.searchPlaceholder')} label={t('assignment.searchLabel')} />

      {error && <Alert>{error}</Alert>}
      {!current && !error && <p className="text-meta text-ink-2">{t('common.loading')}</p>}

      {current && tab === 'waiting' && !q && (
        <>
          <p className="text-meta text-ink-2">{t('assignment.intro')}</p>
          {!current.propozuar && (
            <div data-testid="pa-inspektor">
              <Alert tone="amber">{t('assignment.noInspector')}</Alert>
            </div>
          )}
        </>
      )}

      {current && rows.length === 0 && (
        <Card data-testid="bosh">
          {q ? (
            <EmptyState
              testid="pa-rezultate"
              title={t('assignment.noResults', { q })}
              hint={t('assignment.noResultsHint')}
              action={
                <Button size="sm" variant="secondary" onClick={() => search('')}>
                  {t('search.clear')}
                </Button>
              }
            />
          ) : (
            <EmptyState title={t(EMPTY[tab])} hint={tab === 'waiting' ? t('assignment.emptyHint') : undefined} />
          )}
        </Card>
      )}

      {current && rows.length > 0 && counts[tab] > rows.length && (
        <p className="text-meta text-ink-2" data-testid="me-shume">{t('assignment.showingFirst', { shown: rows.length, count: counts[tab] })}</p>
      )}

      {current &&
        rows.map((item) =>
          tab === 'waiting' ? (
            <QueueCard key={item.id} item={item} proposed={current.propozuar} available={available} busy={busy} onAssign={assign} />
          ) : tab === 'assigned' || tab === 'requests' ? (
            <AssignedCard key={item.id} item={item} available={available} onChanged={changed} />
          ) : (
            <ClosedCard key={item.id} item={item} />
          ),
        )}
    </AppShell>
  )
}
