import { ChevronLeft, ChevronRight, CornerDownLeft } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { useToast } from '../../components/Toast'
import { Alert, Button, Card, Loading, Select } from '../../components/ui'
import { fullName, shortDate, todayIso } from '../caktimi/helpers'
import {
  MAX_LANES,
  agenda,
  dayMonth,
  isWeekend,
  leaveStatus,
  leavesOnDay,
  monthGrid,
  monthKey,
  parseMonth,
  shiftMonth,
  weekBars,
  weekdayIndex,
} from './calendar'
import { DayList, LeaveDrawer, StatusBadge } from './DetajetPushimit'
import { EXTRA_PART, STATUS, STATUS_ORDER, statusText } from './style'

/* "Kalendari i pushimeve" (director) and "Pushimet e mia" (inspector, read-only), STEP 29.
   A month, Monday first: each leave is a bar from its start to the day before its return (↩).
   On a phone the grid becomes an agenda grouped by day. The month is in ?muaji=YYYY-MM and the
   director's inspector filter in ?inspektori=, so a link or a reload keeps them. */

const DAY_HEAD = 28 // px above the bars: the day number
const LANE = 22 // px per bar (a 20 px bar and a 2 px gap)
const MORE_LINE = 16 // the "+N të tjerë" line under the bars
const MIN_ROW = DAY_HEAD + 2 * LANE + MORE_LINE // the smallest week row: two bars and "+N"

/** How many bars fit in a week row: the weeks share the height of their frame (STEP 34). */
function useLanes(frame, weekCount) {
  const [lanes, setLanes] = useState(MAX_LANES)
  useEffect(() => {
    const element = frame.current
    if (!element || typeof ResizeObserver === 'undefined') return undefined
    const observer = new ResizeObserver(() => {
      const row = element.clientHeight / weekCount
      setLanes(Math.max(1, Math.min(MAX_LANES, Math.floor((row - DAY_HEAD - MORE_LINE) / LANE))))
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [frame, weekCount])
  return lanes
}

const position = (start, end) => ({
  left: `calc(${start} * 100% / 7 + 3px)`,
  width: `calc(${end - start + 1} * 100% / 7 - 6px)`,
})

function monthTitle(t, month) {
  const name = t('dates.months', { returnObjects: true })[month.month - 1]
  return `${name.charAt(0).toUpperCase()}${name.slice(1)} ${month.year}`
}

function longDay(t, iso) {
  const weekdays = t('dates.weekdays', { returnObjects: true })
  const months = t('dates.months', { returnObjects: true })
  const [year, month, day] = iso.split('-').map(Number)
  return `${weekdays[(weekdayIndex(iso) + 1) % 7]}, ${day} ${months[month - 1]} ${year}`
}

function Legend() {
  const { t } = useTranslation()
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-2" data-testid="legjenda" aria-label={t('calendar.legend')}>
      {STATUS_ORDER.map((status) => {
        const { Icon, bar } = STATUS[status]
        return (
          <li key={status} className="flex items-center gap-1.5 text-caption font-medium text-ink-2" data-status={status}>
            <span className={`flex h-[18px] items-center gap-1 rounded-[5px] border px-1.5 ${bar}`}>
              <Icon size={12} strokeWidth={2.4} aria-hidden="true" />
              {status === 'overdue' && <span className={`h-2.5 w-3 rounded-[2px] ${EXTRA_PART.overdue}`} />}
              {status === 'late' && <span className={`h-2.5 w-3 rounded-[2px] ${EXTRA_PART.late}`} />}
            </span>
            {t(`calendar.status.${status}`)}
          </li>
        )
      })}
      <li className="flex items-center gap-1.5 text-caption font-medium text-ink-2" data-status="lateDays">
        <span className={`h-[14px] w-5 rounded-[3px] ${EXTRA_PART.late}`} />
        {t('calendar.lateDaysLegend')}
      </li>
      <li className="flex items-center gap-1.5 text-caption font-medium text-ink-2" data-status="returnDay">
        <CornerDownLeft size={14} strokeWidth={2.4} className="text-ink" aria-hidden="true" />
        {t('calendar.returnDayLegend')}
      </li>
    </ul>
  )
}

/** One leave's piece in a week row: its parts (main, late / overdue days) and the ↩ day. */
function Bar({ bar, today, onOpen }) {
  const { t } = useTranslation()
  const { leave, status } = bar
  const { Icon, bar: tone } = STATUS[status]
  const label = t('calendar.barLabel', { name: leave.inspektori, date: dayMonth(leave.data_parashikuar_kthimit) })
  const title = `${label} — ${statusText(t, leave, today)}`
  const top = DAY_HEAD + bar.lane * LANE
  return (
    <>
      {bar.drawn && (
        <button
          type="button"
          onClick={() => onOpen(leave)}
          title={title}
          aria-label={title}
          data-testid="pushim-bar"
          data-id={leave.id}
          data-status={status}
          data-start={bar.start}
          data-end={bar.end}
          className={`absolute flex h-[20px] overflow-hidden border text-left text-[11.5px] leading-none font-semibold shadow-sm hover:brightness-95 focus-visible:outline-2 focus-visible:outline-primary
            ${tone} ${bar.fromBefore ? 'rounded-l-none border-l-0' : 'rounded-l-[6px]'} ${bar.toAfter ? 'rounded-r-none border-r-0' : 'rounded-r-[6px]'}`}
          style={{ ...position(bar.start, bar.end), top }}
        >
          {bar.segments.map((segment, index) => (
            <span
              key={segment.kind}
              data-testid={segment.kind === 'main' ? undefined : 'pushim-vonese'}
              data-kind={segment.kind}
              data-start={segment.start}
              data-end={segment.end}
              className={`flex h-full min-w-0 items-center gap-1 px-1.5 ${segment.kind === 'main' ? '' : EXTRA_PART[segment.kind]}`}
              style={{ flexGrow: segment.end - segment.start + 1, flexBasis: 0 }}
            >
              {index === 0 && (
                <>
                  <Icon size={12} strokeWidth={2.4} className="shrink-0" aria-hidden="true" />
                  <span className="truncate">{label}</span>
                </>
              )}
            </span>
          ))}
        </button>
      )}
      {bar.returnCol !== null && (
        <span
          className="pointer-events-none absolute flex h-[20px] items-center pl-1 text-ink"
          style={{ ...position(bar.returnCol, bar.returnCol), top }}
          data-testid="kthimi-dita"
          data-id={leave.id}
          data-col={bar.returnCol}
          title={t('calendar.returnDayLegend')}
        >
          <CornerDownLeft size={14} strokeWidth={2.4} aria-label={t('calendar.returnDayLegend')} />
        </span>
      )}
    </>
  )
}

function MonthGrid({ month, leaves, today, onOpen, onMore, onDay }) {
  const { t } = useTranslation()
  const weeks = useMemo(() => monthGrid(month), [month])
  const frame = useRef(null)
  const lanes = useLanes(frame, weeks.length)
  const prefix = monthKey(month)
  const weekdays = t('calendar.weekdaysShort', { returnObjects: true })
  return (
    <Card className="hidden min-h-0 flex-1 gap-0 overflow-hidden p-0 md:flex" data-testid="kalendari" data-month={prefix}>
      <div className="grid shrink-0 grid-cols-7 border-b border-line bg-sunken">
        {weekdays.map((name, index) => (
          <div key={name} className={`px-2.5 py-2 text-eyebrow font-bold uppercase ${index >= 5 ? 'text-ink-3' : 'text-ink-2'}`}>
            {name}
          </div>
        ))}
      </div>
      {/* STEP 34: the weeks share the height of the page (at least two bars each); without room, only they scroll */}
      <div ref={frame} className="flex min-h-0 flex-1 flex-col overflow-y-auto" data-lanes={lanes}>
        {weeks.map((week) => {
          const { bars, hidden } = weekBars(leaves, week, today, lanes)
          return (
            <div key={week[0]} className="relative flex-1 border-b border-line last:border-b-0" style={{ minHeight: MIN_ROW }} data-testid="java" data-from={week[0]}>
              <div className="absolute inset-0 grid grid-cols-7">
                {week.map((day) => {
                  const outside = !day.startsWith(prefix)
                  const isToday = day === today
                  const classes = `flex h-full flex-col items-start border-r border-line px-2 pt-1 text-left last:border-r-0
                    ${isWeekend(day) ? 'bg-page/80' : 'bg-white'} ${outside ? 'text-ink-3' : 'text-ink'}`
                  const number = (
                    <span
                      className={`flex h-6 min-w-6 items-center justify-center rounded-full px-1 text-meta font-semibold
                        ${isToday ? 'bg-primary text-white ring-2 ring-primary/25' : ''}`}
                    >
                      {Number(day.slice(8))}
                    </span>
                  )
                  return onDay ? (
                    <button
                      key={day}
                      type="button"
                      onClick={() => onDay(day)}
                      className={`${classes} hover:bg-primary-tint/40 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary`}
                      aria-label={t('calendar.addOn', { date: shortDate(day) })}
                      data-testid="dita"
                      data-date={day}
                      data-today={isToday || undefined}
                    >
                      {number}
                    </button>
                  ) : (
                    <div key={day} className={classes} data-testid="dita" data-date={day} data-today={isToday || undefined}>
                      {number}
                    </div>
                  )
                })}
              </div>
              {bars.map((bar) => (
                <Bar key={bar.leave.id} bar={bar} today={today} onOpen={onOpen} />
              ))}
              {hidden.map((count, col) =>
                count > 0 ? (
                  <button
                    key={col}
                    type="button"
                    onClick={() => onMore(week[col])}
                    className="absolute rounded-sm px-1.5 py-0.5 text-left text-caption font-semibold text-primary hover:bg-primary-tint"
                    style={{ ...position(col, col), top: DAY_HEAD + lanes * LANE + 1 }}
                    data-testid="me-shume"
                    data-date={week[col]}
                  >
                    {t('calendar.more', { count })}
                  </button>
                ) : null,
              )}
            </div>
          )
        })}
      </div>
    </Card>
  )
}

/** On a phone: the days of the month with somebody away, each with its leaves. */
function Agenda({ month, leaves, today, onOpen }) {
  const { t } = useTranslation()
  const groups = agenda(leaves, month, today)
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto md:hidden" data-testid="agjenda">
      {groups.length === 0 && <p className="text-body text-ink-2">{t('calendar.empty')}</p>}
      {groups.map((group) => (
        <section key={group.day} className="flex flex-col gap-2" data-testid="agjenda-dita" data-date={group.day}>
          <h2 className={`text-meta font-bold ${group.day === today ? 'text-primary' : 'text-ink'}`}>
            {longDay(t, group.day)}
            {group.day === today && ` · ${t('calendar.today')}`}
          </h2>
          <ul className="flex flex-col gap-2">
            {group.leaves.map((leave) => (
              <li key={leave.id}>
                <button
                  type="button"
                  onClick={() => onOpen(leave)}
                  className="flex w-full items-center gap-3 rounded-item border border-line bg-white px-3 py-2.5 text-left"
                  data-testid="agjenda-pushim"
                  data-id={leave.id}
                  data-status={leaveStatus(leave, today)}
                >
                  <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                    <span className="truncate text-body font-semibold text-ink">{leave.inspektori}</span>
                    <span className="text-caption text-ink-2">
                      {t('calendar.barLabel', { name: t(`leaveTypes.${leave.lloji}`), date: dayMonth(leave.data_parashikuar_kthimit) })}
                    </span>
                  </span>
                  <StatusBadge leave={leave} today={today} />
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}

/** `mine`: the inspector's own leaves, read-only. Otherwise the director's calendar of everyone. */
export default function Kalendari({ mine = false }) {
  const { t } = useTranslation()
  const toast = useToast()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const today = todayIso()
  const month = parseMonth(params.get('muaji')) ?? parseMonth(today)
  const filter = mine ? '' : (params.get('inspektori') ?? '')
  const [leaves, setLeaves] = useState(null)
  const [inspectors, setInspectors] = useState([])
  const [openId, setOpenId] = useState(null)
  const [moreDay, setMoreDay] = useState(null)
  const [error, setError] = useState('')

  const load = useCallback(
    () =>
      api
        .get(mine ? '/pushimet/te-mia' : '/pushimet')
        .then((response) => setLeaves(response.data))
        .catch((err) => setError(errorMessage(err))),
    [mine],
  )

  useEffect(() => {
    load()
    if (!mine) {
      api
        .get('/inspektore')
        .then((response) => setInspectors(response.data))
        .catch(() => {})
    }
  }, [load, mine])

  const update = (changes) => {
    const next = new URLSearchParams(params)
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    setParams(next, { replace: true })
  }
  const goTo = (target) => update({ muaji: monthKey(target) === monthKey(parseMonth(today)) ? '' : monthKey(target) })

  const shown = useMemo(
    () => (leaves ?? []).filter((leave) => !filter || String(leave.inspektori_id) === filter),
    [leaves, filter],
  )
  const open = (leaves ?? []).find((leave) => leave.id === openId) ?? null

  async function returned() {
    toast(t('leave.returnSaved'))
    await load() // the bar's colour and the badge follow at once
  }

  const shell = mine
    ? { section: 'nav.myLeave', title: t('calendar.myTitle'), subtitle: t('calendar.mySubtitle') }
    : {
        title: t('calendar.title'),
        subtitle: t('calendar.subtitle'),
        back: '/drejtor/pushimet',
        crumbs: [{ key: 'nav.panel', to: '/drejtor' }, { key: 'nav.leave', to: '/drejtor/pushimet' }, { key: 'calendar.title' }],
      }

  return (
    <AppShell {...shell} fill>
      {error && <Alert>{error}</Alert>}

      <div className="flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-1.5">
          <Button variant="secondary" size="sm" onClick={() => goTo(shiftMonth(month, -1))} aria-label={t('calendar.previous')} title={t('calendar.previous')} data-testid="muaji-para">
            <ChevronLeft size={16} aria-hidden="true" />
          </Button>
          <Button variant="secondary" size="sm" onClick={() => goTo(parseMonth(today))} data-testid="sot">
            {t('calendar.today')}
          </Button>
          <Button variant="secondary" size="sm" onClick={() => goTo(shiftMonth(month, 1))} aria-label={t('calendar.next')} title={t('calendar.next')} data-testid="muaji-pas">
            <ChevronRight size={16} aria-hidden="true" />
          </Button>
        </div>
        <h2 className="text-card-title font-bold text-ink" data-testid="muaji" aria-live="polite">
          {monthTitle(t, month)}
        </h2>
        <div className="flex-1" />
        {!mine && (
          <label className="flex items-center gap-2 text-meta font-semibold text-ink-2" htmlFor="filtri-inspektori">
            {t('calendar.filter')}
            <Select id="filtri-inspektori" value={filter} onChange={(e) => update({ inspektori: e.target.value })} className="w-[220px]">
              <option value="">{t('calendar.allInspectors')}</option>
              {inspectors.map((inspector) => (
                <option key={inspector.id} value={inspector.id}>
                  {fullName(inspector)}
                </option>
              ))}
            </Select>
          </label>
        )}
      </div>

      <Legend />

      {leaves === null && !error ? (
        <Loading />
      ) : (
        <>
          <MonthGrid
            month={month}
            leaves={shown}
            today={today}
            onOpen={(leave) => setOpenId(leave.id)}
            onMore={setMoreDay}
            onDay={mine ? null : (day) => navigate(`/drejtor/pushimet?fillimi=${day}`)}
          />
          <Agenda month={month} leaves={shown} today={today} onOpen={(leave) => setOpenId(leave.id)} />
        </>
      )}

      {moreDay && (
        <DayList
          day={moreDay}
          leaves={leavesOnDay(shown, moreDay, today)}
          today={today}
          onOpen={(leave) => {
            setMoreDay(null)
            setOpenId(leave.id)
          }}
          onClose={() => setMoreDay(null)}
        />
      )}
      {open && <LeaveDrawer leave={open} today={today} canRecord={!mine} onReturned={returned} onClose={() => setOpenId(null)} />}
    </AppShell>
  )
}
