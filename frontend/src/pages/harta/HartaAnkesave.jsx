import { BookMarked, List, SlidersHorizontal } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router-dom'
import { api } from '../../api/client'
import AppShell from '../../components/AppShell'
import { Button, Loading } from '../../components/ui'
import { useAuth } from '../../auth/useAuth'
import { inBounds, insideMunicipality, nearest, villageBreaks, villageClass, villageCounts } from './geo'
import { MapLoading, MapProblem } from './MapProblem'
import MapView from './MapView'
import { DATA_TIMEOUT, firstProblem, needsReload, requestProblem } from './problem'
import { activeFilterCount, canCorrect, subcategoryText } from './format'
import { BottomSheet, CaseDetails, CaseList, Controls, FilterCard, Filters, KpiChips, Legend, LegendContent } from './parts'
import PrintSheet from './PrintSheet'
import { PlacementBar, UnlocatedList, UnlocatedPill } from './Unlocated'
import { mapQuery, useMapCases } from './useMapCases'
import { usePlaces } from './usePlaces'
import MapSearch from './MapSearch'
import { withQuery } from '../../utils/search'

/* "Harta e ankesave" (STEP 32): the director sees every case, an inspector only their own;
   citizens never. A full-height map with the filters on the left, the counts on top, the
   controls top-right, the legend bottom-left and the cases in view on the right. On a phone the
   map fills the screen and the filters, the list and the details open as bottom sheets.
   The cases come from GET /harta/rastet, filtered by the server.
   STEP 33: the details show where the point came from; the director and the case's primary
   inspector correct it by dragging the pin ("Korrigjo vendin"), and the director opens the
   learned places ("Vendet e mësuara"). */

const NO_FILTERS = { nenkategorite: [], statuset: [], periudha: '', nga: '', deri: '', inspektori: '', fshati: '' }
// the camera keeps the town clear of the panels that float over the map
const DESKTOP_PADDING = { top: 20, right: 60, bottom: 30, left: 330 }
const PHONE_PADDING = { top: 10, right: 50, bottom: 70, left: 10 }
const SHEET_PADDING = 360 // a bottom sheet covers the lower half of the phone

function useIsPhone() {
  const query = '(max-width: 767px)'
  const [phone, setPhone] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const list = window.matchMedia(query)
    const onChange = () => setPhone(list.matches)
    list.addEventListener('change', onChange)
    return () => list.removeEventListener('change', onChange)
  }, [])
  return phone
}

function stored(key, fallback, allowed) {
  const value = localStorage.getItem(key)
  return allowed.includes(value) ? value : fallback
}

export default function HartaAnkesave() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const director = user.role === 'drejtor'
  const phone = useIsPhone()
  const [params, setParams] = useSearchParams()
  const { places, problem: placesProblem, retry: retryPlaces } = usePlaces()
  const map = useRef(null)
  const frame = useRef(null)

  const [filters, setFilters] = useState(NO_FILTERS)
  const [mode, setMode] = useState(() => stored('harta.shtresa', 'pikat', ['pikat', 'grumbuj', 'nxehtesia', 'fshatrat']))
  const [theme, setTheme] = useState(() => stored('harta.tema', 'light', ['light', 'dark']))
  const [filtersOpen, setFiltersOpen] = useState(() => localStorage.getItem('harta.filtrat') === 'hapur')
  const [selectedId, setSelectedId] = useState(null)
  const [view, setView] = useState(null)
  const [sheet, setSheet] = useState(null)
  const [fullscreen, setFullscreen] = useState(false)
  // the director's "Pa vendndodhje": the list, and the case being placed with its pin
  const [panel, setPanel] = useState(null)
  const [unlocated, setUnlocated] = useState(null)
  const [placing, setPlacing] = useState(null)
  const [placePoint, setPlacePoint] = useState(null)
  const [placeState, setPlaceState] = useState({ saving: false, error: '' })
  const [print, setPrint] = useState(null)

  // STEP 39: the search (?q=) narrows the cases on the server, with the filters
  const query = params.get('q') ?? ''
  const search = useCallback((text) => setParams((current) => withQuery(current, text), { replace: true }), [setParams])
  const searched = useMemo(() => ({ ...filters, q: query }), [filters, query])
  const { cases: loaded, inspectors, unlocated: unlocatedCount, problem: casesProblem, reload, loadedFor } = useMapCases(searched)
  const fresh = loaded !== null && loadedFor === mapQuery(searched) // the cases shown answer this very search
  // the map's own start: 'loading' → 'ready', or its problem (webgl / tiles / timeout)
  const [mapStatus, setMapStatus] = useState('loading')
  const [mapKey, setMapKey] = useState(0)
  const problem = firstProblem(placesProblem, casesProblem, mapStatus)
  const cases = useMemo(() => loaded ?? [], [loaded])
  const inView = useMemo(() => inBounds(cases, view).sort((a, b) => b.data.localeCompare(a.data)), [cases, view])
  const selected = cases.find((c) => c.id === selectedId) ?? null
  const villageNames = useMemo(
    () => (places ? places.fshatrat.features.map((f) => f.properties.emri).sort((a, b) => a.localeCompare(b, 'sq')) : []),
    [places],
  )
  const villages = useMemo(() => {
    const counts = villageCounts(cases)
    const ranges = villageBreaks(counts)
    return { counts, ranges, classOf: (name) => villageClass(ranges, counts[name]?.count ?? 0) }
  }, [cases])

  useEffect(() => localStorage.setItem('harta.shtresa', mode), [mode])
  useEffect(() => localStorage.setItem('harta.tema', theme), [theme])
  useEffect(() => localStorage.setItem('harta.filtrat', filtersOpen ? 'hapur' : 'mbyllur'), [filtersOpen])
  useEffect(() => {
    const onChange = () => setFullscreen(document.fullscreenElement === frame.current)
    document.addEventListener('fullscreenchange', onChange)
    return () => document.removeEventListener('fullscreenchange', onChange)
  }, [])
  useEffect(() => {
    if (!selectedId || phone) return undefined
    const onKey = (event) => event.key === 'Escape' && setSelectedId(null)
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [selectedId, phone])

  // "Hap në hartë" from a case page: /harta?rasti=<id> selects that case once the cases are here
  const wanted = Number(params.get('rasti')) || null
  useEffect(() => {
    if (!wanted || !loaded || !places) return undefined
    const item = loaded.find((c) => c.id === wanted)
    // the map may still be starting: fly a moment later
    const timer = setTimeout(() => {
      if (item) {
        setSelectedId(item.id)
        map.current?.flyTo(item)
        if (phone) setSheet('details')
      }
      setParams((current) => {
        const next = new URLSearchParams(current)
        next.delete('rasti')
        return next
      }, { replace: true })
    }, 300)
    return () => clearTimeout(timer)
  }, [wanted, loaded, places, phone, setParams])

  // a new search: once its results are here, the map shows them all (the list = the cases in view)
  const fitted = useRef('')
  useEffect(() => {
    if (!query || !fresh || fitted.current === query || !loaded?.length || mapStatus !== 'ready') return
    fitted.current = query
    map.current?.fit(loaded)
  }, [query, fresh, loaded, mapStatus])
  useEffect(() => {
    if (!query) fitted.current = ''
  }, [query])

  // printing: the map image is captured first, then the browser's print dialog
  useEffect(() => {
    if (!print) return undefined
    const timer = setTimeout(() => window.print(), 50)
    return () => clearTimeout(timer)
  }, [print])

  const describe = useCallback(
    (c) => [[`#${c.numri}`, 'harta-tooltip-title'], [subcategoryText(t, c.nenkategoria)], ...(c.perafert ? [[t('map.tooltip.approximate'), 'harta-tooltip-note']] : [])],
    [t],
  )
  const describeVillage = useCallback(
    (name, computed) => {
      const entry = villages.counts[name]
      return [
        [name, 'harta-tooltip-title'],
        [entry ? t('map.village.cases', { count: entry.count }) : t('map.village.none')],
        ...(entry?.top ? [[t('map.village.top', { name: subcategoryText(t, entry.top) })]] : []),
        ...(computed ? [[t('map.village.computed'), 'harta-tooltip-note']] : []),
      ]
    },
    [t, villages],
  )
  const label = useCallback((key, params) => t(`map.${key}`, params), [t])

  function pick(item) {
    setSelectedId(item.id)
    map.current?.flyTo(item)
    if (phone) setSheet('details')
  }

  function select(id) {
    setSelectedId(id)
    if (phone) setSheet(id ? 'details' : null)
  }

  function toggleFullscreen() {
    if (document.fullscreenElement) document.exitFullscreen()
    else frame.current?.requestFullscreen?.()
  }

  /** "Provo përsëri": whatever failed is asked again, and the map is started anew. */
  function retry() {
    if (needsReload(mapStatus)) {
      window.location.reload()
      return
    }
    if (placesProblem) retryPlaces()
    if (casesProblem || !loaded) reload()
    if (mapStatus !== 'loading' && mapStatus !== 'ready') {
      setMapStatus('loading')
      setMapKey((key) => key + 1)
    }
  }

  async function loadUnlocated() {
    try {
      const { data } = await api.get('/harta/pa-vendndodhje', { timeout: DATA_TIMEOUT })
      setUnlocated(data)
    } catch (error) {
      // never an empty list for a failed load: it would say "every case is on the map"
      setUnlocated({ problem: requestProblem(error) })
    }
  }

  function retryUnlocated() {
    setUnlocated(null)
    loadUnlocated()
  }

  function openUnlocated() {
    setSelectedId(null)
    setUnlocated(null)
    loadUnlocated()
    if (phone) setSheet('unlocated')
    else setPanel('unlocated')
  }

  function startPlacing(item) {
    setPlacing(item)
    setPlacePoint(null)
    setPlaceState({ saving: false, error: '' })
    setSelectedId(null)
    if (phone) setSheet(null)
  }

  function startCorrecting(item) {
    setPlacing({ ...item, correcting: true })
    setPlacePoint({ lng: item.lng, lat: item.lat }) // the pin starts at the case's point
    setPlaceState({ saving: false, error: '' })
    setSelectedId(null)
    if (phone) setSheet(null)
  }

  const correct = (item) => (canCorrect(user, item) ? startCorrecting : undefined)

  function stopPlacing() {
    setPlacing(null)
    setPlacePoint(null)
  }

  async function savePlace() {
    setPlaceState({ saving: true, error: '' })
    try {
      await api.put(`/harta/rastet/${placing.id}/vendndodhja`, { lat: placePoint.lat, lng: placePoint.lng })
      const placedId = placing.id
      stopPlacing()
      setPlaceState({ saving: false, error: '' })
      reload()
      if (director) loadUnlocated()
      setSelectedId(placedId)
    } catch (err) {
      const code = err.response?.data?.code
      setPlaceState({ saving: false, error: t(code ? `errors.${code}` : 'errors.generic') })
    }
  }

  async function printMap() {
    const image = await map.current?.capture()
    setPrint({ image, at: new Date().toISOString() })
  }

  const placeInside = placePoint && places ? insideMunicipality(places, placePoint.lng, placePoint.lat) : false
  const placeNear = placeInside ? nearest(places, placePoint.lng, placePoint.lat) : null

  const filterCount = activeFilterCount(filters)
  const filterPanel = (
    <Filters
      filters={filters}
      onChange={(next) => setFilters(next ?? NO_FILTERS)}
      inspectors={inspectors}
      villages={villageNames}
      showInspector={director}
    />
  )
  const controls = (
    <Controls
      mode={mode}
      onMode={setMode}
      onZoomIn={() => map.current?.zoomIn()}
      onZoomOut={() => map.current?.zoomOut()}
      fullscreen={fullscreen}
      onFullscreen={toggleFullscreen}
      onHome={() => map.current?.home()}
      theme={theme}
      onTheme={() => setTheme((value) => (value === 'dark' ? 'light' : 'dark'))}
      onPrint={printMap}
    />
  )
  const unlocatedList = (header) => (
    <UnlocatedList items={unlocated} onPlace={startPlacing} onClose={() => setPanel(null)} onRetry={retryUnlocated} header={header} />
  )

  return (
    <AppShell title={t('map.title')} subtitle={t(director ? 'map.subtitle' : 'map.subtitleInspector')} section="nav.map" fill>
      <div
        ref={frame}
        className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-card-lg border border-line bg-page max-md:fixed max-md:inset-x-0 max-md:top-14 max-md:bottom-0 max-md:z-20 max-md:h-auto max-md:min-h-0 max-md:rounded-none max-md:border-0 print:hidden"
        data-testid="map-page"
        data-loaded={loaded ? 'true' : 'false'}
        data-problem={problem ?? ''}
      >
        <div className="flex shrink-0 flex-wrap items-center gap-x-3 gap-y-2 border-b border-line bg-surface px-3 py-2 max-md:px-2">
          <KpiChips cases={inView} />
          {director && <UnlocatedPill count={unlocatedCount} onOpen={openUnlocated} />}
          <MapSearch
            query={query}
            onSearch={search}
            cases={fresh ? loaded : null}
            places={places}
            loading={!fresh}
            onCase={(item) => {
              fitted.current = query // the user's choice wins over the automatic view of the results
              pick(item)
            }}
            onPlace={(place) => {
              fitted.current = query
              map.current?.flyTo(place, place.zoom, true)
            }}
            className="max-md:order-last max-md:w-full md:ml-auto md:w-[340px]"
          />
          {director && (
            <Button variant="secondary" size="sm" to="/harta/vendet-e-mesuara" className="shrink-0" data-testid="open-learned">
              <BookMarked size={15} aria-hidden="true" /> <span className="max-md:sr-only">{t('map.learned.open')}</span>
            </Button>
          )}
        </div>
        <div className="flex min-h-0 flex-1">
        <div className="relative min-w-0 flex-1">
          {problem ? <MapProblem problem={problem} onRetry={retry} /> : (!places || mapStatus === 'loading' || !loaded) && <MapLoading />}
          {places && (
            <MapView
              key={mapKey}
              ref={map}
              onStatus={setMapStatus}
              komunaButton={false} // its own "Qendro te Komuna" is in the controls
              places={places}
              cases={cases}
              mode={mode}
              theme={theme}
              selectedId={selectedId}
              villages={villages}
              describe={describe}
              describeVillage={describeVillage}
              label={label}
              onSelect={select}
              onView={setView}
              onVillage={(name) => setFilters((current) => ({ ...current, fshati: name }))}
              placing={Boolean(placing)}
              onPlace={(at) => setPlacePoint({ lng: at.lng, lat: at.lat })}
              pin={placing ? placePoint : null}
              pinDraggable
              onPin={(at) => setPlacePoint({ lng: at.lng, lat: at.lat })}
              padding={phone ? { ...PHONE_PADDING, bottom: sheet ? SHEET_PADDING : PHONE_PADDING.bottom } : { ...DESKTOP_PADDING, left: filtersOpen ? 330 : 70 }}
            />
          )}

          {placing && (
            <div className={`absolute z-10 ${phone ? 'inset-x-2 top-2 mr-12' : `top-3 right-16 ${filtersOpen ? 'left-[324px]' : 'left-[72px]'}`}`}>
              <PlacementBar
                item={placing}
                title={placing.correcting ? t('map.correct.title', { numri: placing.numri }) : undefined}
                hint={placing.correcting ? t('map.correct.hint') : undefined}
                point={placePoint}
                inside={placeInside}
                near={placeNear}
                saving={placeState.saving}
                error={placeState.error}
                onSave={savePlace}
                onCancel={stopPlacing}
              />
            </div>
          )}

          {!phone && (
            <>
              <div className="absolute top-3 bottom-9 left-3 flex items-start">
                <FilterCard open={filtersOpen} onToggle={() => setFiltersOpen((v) => !v)} count={filterCount}>
                  {filterPanel}
                </FilterCard>
              </div>
              <div className={`absolute bottom-9 ${filtersOpen ? 'left-[324px]' : 'left-[72px]'}`}>
                <Legend mode={mode} ranges={villages.ranges} />
              </div>
            </>
          )}

          {phone && (
            <>
              <div className="absolute bottom-9 left-1/2 flex -translate-x-1/2 gap-2">
                <button type="button" onClick={() => setSheet('filters')} className="flex items-center gap-2 rounded-pill bg-sidebar px-4 py-2.5 text-meta font-semibold text-white shadow-[0_6px_18px_rgba(15,23,42,0.25)]" data-testid="open-filters">
                  <SlidersHorizontal size={15} aria-hidden="true" /> {t('map.phone.filters')}
                  {filterCount > 0 && <span className="rounded-pill bg-primary px-1.5 text-micro font-bold">{filterCount}</span>}
                </button>
                <button type="button" onClick={() => setSheet('list')} className="flex items-center gap-2 rounded-pill bg-surface px-4 py-2.5 text-meta font-semibold text-ink shadow-[0_6px_18px_rgba(15,23,42,0.18)]" data-testid="open-list">
                  <List size={15} aria-hidden="true" /> {t('map.phone.list')} <span className="text-ink-2">{inView.length}</span>
                </button>
              </div>
              {sheet === 'filters' && (
                <BottomSheet title={t('map.filters.title')} onClose={() => setSheet(null)} testid="sheet-filters">
                  <div className="flex flex-col gap-5 px-4 pb-6">
                    {filterPanel}
                    <LegendContent mode={mode} ranges={villages.ranges} allIcons />
                  </div>
                </BottomSheet>
              )}
              {sheet === 'list' && (
                <BottomSheet title={`${t('map.list.title')} (${inView.length})`} onClose={() => setSheet(null)} testid="sheet-list">
                  <CaseList cases={inView} selectedId={selectedId} onPick={pick} query={cases.length === 0 ? query : ''} onClear={() => search('')} />
                </BottomSheet>
              )}
              {sheet === 'details' && selected && (
                <BottomSheet title={`#${selected.numri}`} onClose={() => select(null)} testid="sheet-details" peek>
                  <CaseDetails item={selected} places={places} showInspector onClose={() => select(null)} header={false} onCorrect={correct(selected)} />
                </BottomSheet>
              )}
              {sheet === 'unlocated' && (
                <BottomSheet title={t('map.unlocated.title')} onClose={() => setSheet(null)} testid="sheet-unlocated">
                  {unlocatedList(false)}
                </BottomSheet>
              )}
            </>
          )}

          <div className={`absolute ${phone ? 'top-2 right-2' : 'top-3 right-3'}`}>{controls}</div>
        </div>

        {!phone && (
          <aside className="flex w-[340px] shrink-0 flex-col border-l border-line bg-surface" aria-label={t(panel === 'unlocated' && !selected ? 'map.unlocated.title' : 'map.list.title')}>
            {selected ? (
              <CaseDetails item={selected} places={places} showInspector onBack={() => setSelectedId(null)} onClose={() => setSelectedId(null)} backLabel={t(panel === 'unlocated' ? 'map.unlocated.back' : 'map.drawer.back')} onCorrect={correct(selected)} />
            ) : panel === 'unlocated' ? (
              unlocatedList(true)
            ) : (
              <>
                <header className="flex items-center justify-between border-b border-line px-4 py-3">
                  <span className="text-body font-bold text-ink">{t('map.list.title')}</span>
                  <span className="rounded-pill bg-neutral-tint px-2 py-0.5 text-caption font-semibold text-ink-2" data-testid="list-count">{inView.length}</span>
                </header>
                <div className="min-h-0 flex-1 overflow-y-auto">
                  {loaded ? (
                    <CaseList cases={inView} selectedId={selectedId} onPick={pick} query={cases.length === 0 ? query : ''} onClear={() => search('')} />
                  ) : problem ? (
                    <p className="px-4 py-6 text-meta text-ink-2" data-testid="list-error">{t('map.problem.list')}</p>
                  ) : (
                    <Loading className="mt-8" />
                  )}
                </div>
              </>
            )}
          </aside>
        )}
        </div>
      </div>
      {print && (
        <PrintSheet
          image={print.image}
          printedAt={print.at}
          filters={searched}
          inspectors={inspectors}
          mode={mode}
          ranges={villages.ranges}
          total={cases.length}
        />
      )}
    </AppShell>
  )
}
