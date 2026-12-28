import {
  ArrowLeft, ChevronDown, ChevronLeft, ChevronUp, Flame, Home, Layers, Map as MapIcon, Maximize, Minimize, Minus, Moon,
  MapPinOff, Move, Plus, Printer, SlidersHorizontal, Sun, X, CircleDot, Boxes,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { statusLabel } from '../../labels'
import { Alert, Button, Pill } from '../../components/ui'
import { GROUPS, GROUP_TONE, HEAT_COLORS, LAYERS, PERIODS, SUBCATEGORIES, VILLAGE_SCALE, statusGroup } from './constants'
import { activeFilterCount, day, locationSource, subcategoryText } from './format'
import { clusterSvg, glyphUrl, markerUrl, subcategoryIconUrl, svgUrl } from './markers'
import DirectionsButton from './Directions'

/* The panels around the map of "Harta e ankesave" (STEP 32). */

const FLOAT = 'rounded-card-lg border border-line bg-surface shadow-[0_4px_16px_rgba(15,23,42,0.08)]'
const CLUSTER_SAMPLE = clusterSvg({ pritje: 3, proces: 5, mbyllur: 3, anuluar: 1 }, 12)
const CHIP = 'inline-flex shrink-0 items-center gap-1.5 rounded-pill px-3 py-1 text-meta'

/** A status in words with its group glyph: the status is never told by colour alone. */
export function StatusPill({ status }) {
  const { t } = useTranslation()
  const group = statusGroup(status)
  return (
    <Pill tone={GROUP_TONE[group]}>
      <img src={glyphUrl(group, 12)} alt="" className="mr-1 h-3 w-3" />
      {statusLabel(t, status)}
    </Pill>
  )
}

function Toggle({ active, onClick, children, testid, label }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      aria-label={label}
      data-testid={testid}
      className={`inline-flex items-center gap-1.5 rounded-pill border px-2.5 py-1.5 text-caption font-semibold transition-colors ${
        active ? 'border-primary bg-primary-tint text-primary' : 'border-line bg-surface text-ink-2 hover:border-line-strong'
      }`}
    >
      {children}
    </button>
  )
}

/** The filters: subcategory, status group, period, inspector (director) and village. */
export function Filters({ filters, onChange, inspectors, villages, showInspector }) {
  const { t } = useTranslation()
  const set = (patch) => onChange({ ...filters, ...patch })
  const flip = (list, value) => (list.includes(value) ? list.filter((v) => v !== value) : [...list, value])
  const label = 'text-eyebrow font-semibold tracking-wide text-ink-2 uppercase'
  return (
    <div className="flex flex-col gap-4" data-testid="map-filters">
      <section className="flex flex-col gap-2">
        <span className={label}>{t('map.filters.subcategory')}</span>
        <div className="flex flex-wrap gap-1.5">
          {SUBCATEGORIES.map((key) => (
            <Toggle key={key} active={filters.nenkategorite.includes(key)} onClick={() => set({ nenkategorite: flip(filters.nenkategorite, key) })} testid={`filter-sub-${key}`}>
              <img src={subcategoryIconUrl(key, filters.nenkategorite.includes(key) ? '#0d9488' : '#64748b')} alt="" className="h-3.5 w-3.5" />
              {subcategoryText(t, key)}
            </Toggle>
          ))}
        </div>
      </section>
      <section className="flex flex-col gap-2">
        <span className={label}>{t('map.filters.status')}</span>
        <div className="flex flex-wrap gap-1.5">
          {GROUPS.map((group) => (
            <Toggle key={group} active={filters.statuset.includes(group)} onClick={() => set({ statuset: flip(filters.statuset, group) })} testid={`filter-status-${group}`}>
              <img src={glyphUrl(group, 13)} alt="" className="h-[13px] w-[13px]" />
              {t(`map.groups.${group}`)}
            </Toggle>
          ))}
        </div>
      </section>
      <section className="flex flex-col gap-2">
        <span className={label}>{t('map.filters.period')}</span>
        <div className="grid grid-cols-5 rounded-btn border border-line bg-sunken p-0.5" role="group" aria-label={t('map.filters.period')}>
          {['', ...PERIODS].map((period) => (
            <button
              key={period || 'all'}
              type="button"
              aria-pressed={filters.periudha === period}
              onClick={() => set({ periudha: period })}
              data-testid={`period-${period || 'all'}`}
              className={`rounded-sm px-1 py-1.5 text-caption font-semibold ${filters.periudha === period ? 'bg-surface text-ink shadow-card' : 'text-ink-2 hover:text-ink'}`}
            >
              {t(`map.periods.${period || 'all'}`)}
            </button>
          ))}
        </div>
        {filters.periudha === 'custom' && (
          <div className="grid grid-cols-2 gap-2">
            <label className="flex flex-col gap-1 text-caption text-ink-2">
              {t('map.filters.from')}
              <input type="date" value={filters.nga} max={filters.deri || undefined} onChange={(e) => set({ nga: e.target.value })} className="rounded-sm border border-line px-2 py-1.5 text-meta text-ink" data-testid="period-from" />
            </label>
            <label className="flex flex-col gap-1 text-caption text-ink-2">
              {t('map.filters.to')}
              <input type="date" value={filters.deri} min={filters.nga || undefined} onChange={(e) => set({ deri: e.target.value })} className="rounded-sm border border-line px-2 py-1.5 text-meta text-ink" data-testid="period-to" />
            </label>
          </div>
        )}
      </section>
      {showInspector && (
        <label className="flex flex-col gap-2">
          <span className={label}>{t('map.filters.inspector')}</span>
          <select value={filters.inspektori} onChange={(e) => set({ inspektori: e.target.value })} className="rounded-sm border border-line bg-surface px-2.5 py-2 text-meta text-ink" data-testid="filter-inspector">
            <option value="">{t('map.filters.allInspectors')}</option>
            {inspectors.map((inspector) => (
              <option key={inspector.id} value={inspector.id}>{inspector.emri}</option>
            ))}
          </select>
        </label>
      )}
      <label className="flex flex-col gap-2">
        <span className={label}>{t('map.filters.village')}</span>
        <select value={filters.fshati} onChange={(e) => set({ fshati: e.target.value })} className="rounded-sm border border-line bg-surface px-2.5 py-2 text-meta text-ink" data-testid="filter-village">
          <option value="">{t('map.filters.allVillages')}</option>
          {villages.map((name) => (
            <option key={name} value={name}>{name}</option>
          ))}
        </select>
      </label>
      {activeFilterCount(filters) > 0 && (
        <Button variant="secondary" size="sm" onClick={() => onChange(null)} data-testid="filters-clear">
          {t('map.filters.clear')}
        </Button>
      )}
    </div>
  )
}

/** The left filter card on a computer; it folds into a narrow tab. */
export function FilterCard({ open, onToggle, count, children }) {
  const { t } = useTranslation()
  if (!open) {
    return (
      <button type="button" onClick={onToggle} className={`${FLOAT} flex flex-col items-center gap-2 px-2.5 py-3 text-ink-2 hover:text-ink`} aria-label={t('map.filters.expand')} aria-expanded="false" data-testid="filters-open">
        <SlidersHorizontal size={18} aria-hidden="true" />
        {count > 0 && <span className="min-w-[20px] rounded-pill bg-primary px-1.5 py-0.5 text-micro font-bold text-white">{count}</span>}
      </button>
    )
  }
  return (
    <aside className={`${FLOAT} flex max-h-full w-[300px] flex-col`} aria-label={t('map.filters.title')}>
      <header className="flex items-center justify-between border-b border-line px-4 py-3">
        <span className="flex items-center gap-2 text-body font-bold text-ink">
          <SlidersHorizontal size={16} aria-hidden="true" className="text-primary" />
          {t('map.filters.title')}
          {count > 0 && <span className="rounded-pill bg-primary-tint px-2 py-0.5 text-caption font-semibold text-primary">{t('map.filters.active', { count })}</span>}
        </span>
        <button type="button" onClick={onToggle} className="rounded-sm p-1 text-ink-2 hover:bg-neutral-tint hover:text-ink" aria-label={t('map.filters.collapse')} aria-expanded="true" data-testid="filters-close">
          <ChevronLeft size={18} aria-hidden="true" />
        </button>
      </header>
      <div className="overflow-y-auto px-4 py-4">{children}</div>
    </aside>
  )
}

/** The counts of the cases in view: total and one chip per status group. */
export function KpiChips({ cases }) {
  const { t } = useTranslation()
  const counts = Object.fromEntries(GROUPS.map((group) => [group, 0]))
  for (const c of cases) counts[statusGroup(c.status)] += 1
  return (
    <div className="flex min-w-0 gap-1.5 overflow-x-auto [scrollbar-width:none]" data-testid="kpi" aria-live="polite">
      <span className={`${CHIP} bg-sidebar text-on-dark-2`}>
        {t('map.total')} <b className="text-white" data-testid="kpi-total">{cases.length}</b>
      </span>
      {GROUPS.map((group) => (
        <span key={group} className={`${CHIP} border border-line bg-surface text-ink-2`} data-testid={`kpi-${group}`}>
          <img src={glyphUrl(group, 14)} alt="" className="h-3.5 w-3.5" />
          {t(`map.groups.${group}`)} <b className="text-ink">{counts[group]}</b>
        </span>
      ))}
    </div>
  )
}

function ControlButton({ label, onClick, children, pressed, testid }) {
  return (
    <span className="group/tip relative inline-flex">
      <button
        type="button"
        onClick={onClick}
        aria-label={label}
        aria-pressed={pressed}
        data-testid={testid}
        className="flex h-9 w-9 items-center justify-center bg-surface text-ink-2 hover:bg-sunken hover:text-ink focus-visible:relative focus-visible:z-10"
      >
        {children}
      </button>
      <span role="tooltip" className="pointer-events-none absolute top-1/2 right-full z-40 mr-2 hidden -translate-y-1/2 rounded-sm bg-ink px-2 py-1 text-caption font-medium whitespace-nowrap text-white group-focus-within/tip:block group-hover/tip:block">
        {label}
      </span>
    </span>
  )
}

const LAYER_ICONS = { pikat: CircleDot, grumbuj: Boxes, nxehtesia: Flame, fshatrat: MapIcon }

/** Top-right: the layer switcher, zoom, fullscreen, back to Vushtrri, light/dark, print. */
export function Controls({ mode, onMode, onZoomIn, onZoomOut, fullscreen, onFullscreen, onHome, theme, onTheme, onPrint }) {
  const { t } = useTranslation()
  const [layersOpen, setLayersOpen] = useState(false)
  const box = useRef(null)
  useEffect(() => {
    if (!layersOpen) return undefined
    const close = (event) => {
      if (event.type === 'keydown' ? event.key === 'Escape' : !box.current?.contains(event.target)) setLayersOpen(false)
    }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', close)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', close)
    }
  }, [layersOpen])
  const group = 'flex flex-col divide-y divide-line overflow-hidden rounded-btn border border-line shadow-[0_4px_16px_rgba(15,23,42,0.08)]'
  return (
    <div className="flex flex-col items-end gap-2" ref={box}>
      <div className="relative">
        <div className={group}>
          <ControlButton label={t('map.controls.layers')} onClick={() => setLayersOpen((open) => !open)} pressed={layersOpen} testid="layers-button">
            <Layers size={17} aria-hidden="true" />
          </ControlButton>
        </div>
        {layersOpen && (
          <div className={`${FLOAT} absolute top-0 right-11 z-20 w-[220px] p-1.5`} role="radiogroup" aria-label={t('map.layers.title')} data-testid="layers-menu">
            {LAYERS.map((key) => {
              const Icon = LAYER_ICONS[key]
              return (
                <button
                  key={key}
                  type="button"
                  role="radio"
                  aria-checked={mode === key}
                  onClick={() => {
                    onMode(key)
                    setLayersOpen(false)
                  }}
                  data-testid={`layer-${key}`}
                  className={`flex w-full items-center gap-2.5 rounded-sm px-2.5 py-2 text-left text-meta font-semibold ${mode === key ? 'bg-primary-tint text-primary' : 'text-ink-2 hover:bg-sunken hover:text-ink'}`}
                >
                  <Icon size={16} aria-hidden="true" />
                  {t(`map.layers.${key}`)}
                </button>
              )
            })}
          </div>
        )}
      </div>
      <div className={group}>
        <ControlButton label={t('map.controls.zoomIn')} onClick={onZoomIn} testid="zoom-in"><Plus size={17} aria-hidden="true" /></ControlButton>
        <ControlButton label={t('map.controls.zoomOut')} onClick={onZoomOut} testid="zoom-out"><Minus size={17} aria-hidden="true" /></ControlButton>
      </div>
      <div className={group}>
        <ControlButton label={t(fullscreen ? 'map.controls.exitFullscreen' : 'map.controls.fullscreen')} onClick={onFullscreen} testid="fullscreen">
          {fullscreen ? <Minimize size={16} aria-hidden="true" /> : <Maximize size={16} aria-hidden="true" />}
        </ControlButton>
        <ControlButton label={t('map.controls.home')} onClick={onHome} testid="home"><Home size={16} aria-hidden="true" /></ControlButton>
        <ControlButton label={t(theme === 'dark' ? 'map.controls.light' : 'map.controls.dark')} onClick={onTheme} testid="theme">
          {theme === 'dark' ? <Sun size={16} aria-hidden="true" /> : <Moon size={16} aria-hidden="true" />}
        </ControlButton>
        <ControlButton label={t('map.controls.print')} onClick={onPrint} testid="print"><Printer size={16} aria-hidden="true" /></ControlButton>
      </div>
    </div>
  )
}

function rangeText(t, range) {
  if (range.to === null) return t('map.legend.rangeOpen', { from: range.from })
  if (range.from === range.to) return String(range.from)
  return t('map.legend.range', { from: range.from, to: range.to })
}

/** What the colours, glyphs and icons mean, plus the scale of the active layer. */
export function LegendContent({ mode, ranges, allIcons = false }) {
  const { t } = useTranslation()
  const [icons, setIcons] = useState(allIcons)
  const heading = 'text-eyebrow font-semibold tracking-wide text-ink-2 uppercase'
  return (
    <div className="flex flex-col gap-3" data-testid="legend">
      {mode === 'nxehtesia' && (
        <section className="flex flex-col gap-1.5">
          <span className={heading}>{t('map.layers.nxehtesia')}</span>
          <span className="h-2.5 rounded-pill" style={{ background: `linear-gradient(90deg, rgba(13,148,136,0.35), ${HEAT_COLORS.join(', ')})` }} />
          <span className="flex justify-between text-caption text-ink-2">
            <span>{t('map.legend.few')}</span>
            <span>{t('map.legend.many')}</span>
          </span>
        </section>
      )}
      {mode === 'fshatrat' && (
        <section className="flex flex-col gap-1.5" data-testid="legend-villages">
          <span className={heading}>{t('map.legend.villages')}</span>
          {ranges.map((range, index) => (
            <span key={range.from} className="flex items-center gap-2 text-caption text-ink-2">
              <span className="h-3 w-5 rounded-[3px] border border-line" style={{ background: VILLAGE_SCALE[ranges.length <= 1 ? 0 : Math.round((index * (VILLAGE_SCALE.length - 1)) / (ranges.length - 1))] }} />
              {rangeText(t, range)} {t('map.legend.complaints')}
            </span>
          ))}
          <span className="mt-1 flex items-center gap-2 text-caption text-ink-2">
            <span className="h-0 w-5 border-t-[1.5px] border-ink-2" />
            {t('map.legend.borderOsm')}
          </span>
          <span className="flex items-center gap-2 text-caption text-ink-2" data-testid="legend-computed">
            <span className="h-0 w-5 border-t-[1.5px] border-dashed border-ink-2" />
            {t('map.legend.borderComputed')}
          </span>
        </section>
      )}
      <section className="flex flex-col gap-1.5">
        <span className={heading}>{t('map.legend.status')}</span>
        <div className="grid grid-cols-2 gap-x-3 gap-y-1.5">
          {GROUPS.map((group) => (
            <span key={group} className="flex items-center gap-1.5 text-caption text-ink-2">
              <img src={glyphUrl(group, 14)} alt="" className="h-3.5 w-3.5" />
              {t(`map.groups.${group}`)}
            </span>
          ))}
        </div>
      </section>
      <section className="flex flex-col gap-1.5">
        <span className={heading}>{t('map.legend.markers')}</span>
        <div className="grid grid-cols-2 gap-x-3 gap-y-1.5">
          <span className="flex items-center gap-1.5 text-caption text-ink-2">
            <img src={markerUrl('proces', 'uje', false)} alt="" className="h-6 w-6" />
            {t('map.legend.exact')}
          </span>
          <span className="flex items-center gap-1.5 text-caption text-ink-2">
            <img src={markerUrl('proces', 'uje', true)} alt="" className="h-6 w-6" />
            {t('map.legend.approximate')}
          </span>
        </div>
        <span className="flex items-center gap-1.5 text-caption text-ink-2">
          <span className="relative flex h-6 w-6 shrink-0 items-center justify-center">
            <img src={svgUrl(CLUSTER_SAMPLE.svg)} alt="" className="absolute inset-0 h-6 w-6" />
            <span className="relative text-micro font-bold text-white">12</span>
          </span>
          {t('map.legend.cluster')}
        </span>
      </section>
      <section className="flex flex-col gap-1.5">
        <button
          type="button"
          onClick={() => setIcons((v) => !v)}
          aria-expanded={icons}
          className={`flex items-center justify-between ${heading} hover:text-ink`}
          data-testid="legend-icons"
        >
          {t('map.legend.subcategories')}
          {icons ? <ChevronUp size={14} aria-hidden="true" /> : <ChevronDown size={14} aria-hidden="true" />}
        </button>
        {icons && (
          <div className="grid grid-cols-2 gap-x-3 gap-y-1">
            {SUBCATEGORIES.map((key) => (
              <span key={key} className="flex items-center gap-1.5 text-caption text-ink-2">
                <img src={subcategoryIconUrl(key)} alt="" className="h-3.5 w-3.5" />
                <span className="truncate">{subcategoryText(t, key)}</span>
              </span>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}

/** The legend card at the bottom-left; it folds to its title. */
export function Legend({ mode, ranges }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(true)
  return (
    <div className={`${FLOAT} w-[264px] overflow-hidden`}>
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} className="flex w-full items-center justify-between px-3.5 py-2.5 text-meta font-bold text-ink" data-testid="legend-toggle">
        {t('map.legend.title')}
        {open ? <ChevronDown size={16} aria-hidden="true" /> : <ChevronUp size={16} aria-hidden="true" />}
      </button>
      {open && <div className="max-h-[42vh] overflow-y-auto border-t border-line px-3.5 py-3"><LegendContent mode={mode} ranges={ranges} /></div>}
    </div>
  )
}

/** "Rastet në pamje": the cases inside the visible map, synced with it. */
export function CaseList({ cases, selectedId, onPick, query, onClear }) {
  const { t } = useTranslation()
  if (cases.length === 0 && query) {
    // STEP 39: a search that found nothing says so (not "nothing in this view")
    return (
      <div className="flex flex-col items-center gap-1.5 px-5 py-10 text-center" data-testid="list-no-results">
        <MapPinOff size={20} className="text-ink-3" aria-hidden="true" />
        <p className="text-body font-semibold text-ink">{t('map.search.noResults', { q: query })}</p>
        <p className="text-meta text-ink-2">{t('map.search.noResultsHint')}</p>
        {onClear && (
          <button type="button" onClick={onClear} className="mt-1 text-meta font-semibold text-primary hover:underline" data-testid="list-clear-search">
            {t('search.clear')}
          </button>
        )}
      </div>
    )
  }
  if (cases.length === 0) {
    return (
      <div className="flex flex-col items-center gap-1.5 px-5 py-10 text-center" data-testid="list-empty">
        <MapPinOff size={20} className="text-ink-3" aria-hidden="true" />
        <p className="text-body font-semibold text-ink">{t('map.list.empty')}</p>
        <p className="text-meta text-ink-2">{t('map.list.emptyHint')}</p>
      </div>
    )
  }
  return (
    <ul className="flex flex-col divide-y divide-line" data-testid="case-list">
      {cases.map((c) => (
        <li key={c.id}>
          <button
            type="button"
            onClick={() => onPick(c)}
            aria-current={selectedId === c.id ? 'true' : undefined}
            data-testid="case-row"
            data-id={c.id}
            className={`flex w-full items-center gap-3 px-4 py-2.5 text-left hover:bg-sunken focus-visible:bg-sunken ${selectedId === c.id ? 'bg-primary-tint/60' : ''}`}
          >
            <img src={markerUrl(statusGroup(c.status), c.nenkategoria, c.perafert)} alt="" className="h-8 w-8 shrink-0" />
            <span className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="flex items-center gap-1.5">
                <span className="text-meta font-bold text-ink">#{c.numri}</span>
                {c.perafert && <span className="rounded-tag border border-dashed border-line-strong px-1 text-micro font-semibold text-ink-2" title={t('map.tooltip.approximate')}>≈</span>}
              </span>
              <span className="truncate text-caption text-ink-2">{subcategoryText(t, c.nenkategoria)} · {c.vendbanimi}</span>
            </span>
            <span className="flex flex-col items-end gap-1">
              <StatusPill status={c.status} />
              <span className="text-micro text-ink-2">{day(c.data)}</span>
            </span>
          </button>
        </li>
      ))}
    </ul>
  )
}

/** The details of one case. Never the complainant's identity. The details scroll and the actions
    stay in view below them (on a 768 px screen the details are taller than the panel). */
export function CaseDetails({ item, places, showInspector, onBack, onClose, backLabel, header = true, onCorrect }) {
  const { t } = useTranslation()
  const group = statusGroup(item.status)
  const row = 'flex items-center justify-between gap-3 py-2.5 text-meta'
  return (
    <div className="flex min-h-0 flex-1 flex-col" data-testid="drawer">
      {header && (
      <header className="flex items-center justify-between gap-2 border-b border-line px-4 py-2.5">
        {onBack ? (
          <button type="button" onClick={onBack} className="flex items-center gap-1 rounded-sm px-1 py-1 text-meta font-semibold text-ink-2 hover:text-ink" data-testid="drawer-back">
            <ArrowLeft size={15} aria-hidden="true" /> {backLabel}
          </button>
        ) : <span />}
        <button type="button" onClick={onClose} aria-label={t('map.drawer.close')} className="rounded-sm p-1 text-ink-2 hover:bg-neutral-tint hover:text-ink" data-testid="drawer-close">
          <X size={17} aria-hidden="true" />
        </button>
      </header>
      )}
      <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto px-4 py-4" data-testid="drawer-body">
        <div className="flex items-center gap-3">
          <img src={markerUrl(group, item.nenkategoria, item.perafert)} alt="" className="h-11 w-11" />
          <div className="flex flex-col">
            <span className="text-eyebrow font-semibold tracking-wide text-ink-2 uppercase">{t('map.drawer.case')}</span>
            <span className="text-card-title font-bold text-ink" data-testid="drawer-number">#{item.numri}</span>
          </div>
        </div>
        {item.perafert && <Alert tone="amber">{t('map.drawer.approximateHint')}</Alert>}
        <div className="flex flex-col divide-y divide-line border-y border-line">
          <div className={row}>
            <span className="text-ink-2">{t('map.drawer.subcategory')}</span>
            <span className="flex items-center gap-1.5 font-semibold text-ink">
              <img src={subcategoryIconUrl(item.nenkategoria)} alt="" className="h-3.5 w-3.5" />
              {subcategoryText(t, item.nenkategoria)}
            </span>
          </div>
          <div className={row}>
            <span className="text-ink-2">{t('map.drawer.status')}</span>
            <StatusPill status={item.status} />
          </div>
          <div className={row}>
            <span className="text-ink-2">{t('map.drawer.date')}</span>
            <span className="font-semibold text-ink">{day(item.data)}</span>
          </div>
          <div className={row}>
            <span className="text-ink-2">{t('map.drawer.village')}</span>
            <span className="font-semibold text-ink">{item.vendbanimi ?? '—'}</span>
          </div>
          <div className={row}>
            <span className="text-ink-2">{t('map.source.label')}</span>
            <span className="text-right font-semibold text-ink" data-testid="drawer-source">{locationSource(t, item)}</span>
          </div>
          {showInspector && (
            <div className={row}>
              <span className="text-ink-2">{t('map.drawer.inspector')}</span>
              <span className="font-semibold text-ink" data-testid="drawer-inspector">{item.inspektori ?? t('map.drawer.unassigned')}</span>
            </div>
          )}
        </div>
      </div>
      <div className="flex shrink-0 flex-col gap-2 border-t border-line bg-surface px-4 py-3" data-testid="drawer-actions">
        <Button to={`/kerkesat/${item.id}/kategorizim`} data-testid="drawer-open">{t('map.drawer.open')}</Button>
        <DirectionsButton places={places} point={item.lat != null && item.lng != null ? item : null} size="md" full testid="drawer-directions" />
        {onCorrect && (
          <Button variant="secondary" onClick={() => onCorrect(item)} data-testid="drawer-correct">
            <Move size={15} aria-hidden="true" /> {t('map.correct.button')}
          </Button>
        )}
      </div>
    </div>
  )
}

/** A phone bottom sheet: a drag handle, a title, × and Esc; a swipe down closes it. */
export function BottomSheet({ title, onClose, children, testid, peek = false }) {
  const { t } = useTranslation()
  const [drag, setDrag] = useState(0)
  const start = useRef(null)
  useEffect(() => {
    const onKey = (event) => event.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])
  const handlers = {
    onPointerDown: (event) => {
      start.current = event.clientY
      event.currentTarget.setPointerCapture?.(event.pointerId)
    },
    onPointerMove: (event) => start.current !== null && setDrag(Math.max(0, event.clientY - start.current)),
    onPointerUp: () => {
      if (drag > 80) onClose()
      start.current = null
      setDrag(0)
    },
  }
  return (
    <div
      role="dialog"
      aria-label={title}
      data-testid={testid}
      className={`absolute inset-x-0 bottom-0 z-30 flex flex-col rounded-t-card-lg border-t border-line bg-surface shadow-[0_-8px_24px_rgba(15,23,42,0.14)] ${peek ? 'max-h-[55%]' : 'max-h-[78%]'}`}
      style={{ transform: `translateY(${drag}px)` }}
    >
      <div className="flex cursor-grab touch-none justify-center pt-2 pb-1" {...handlers} data-testid="sheet-handle">
        <span className="h-1.5 w-10 rounded-pill bg-line-strong" />
      </div>
      <header className="flex items-center justify-between px-4 pb-2">
        <span className="text-body font-bold text-ink">{title}</span>
        <button type="button" onClick={onClose} aria-label={t('common.close')} className="rounded-sm p-1 text-ink-2 hover:bg-neutral-tint" data-testid="sheet-close">
          <X size={18} aria-hidden="true" />
        </button>
      </header>
      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">{children}</div>
    </div>
  )
}
