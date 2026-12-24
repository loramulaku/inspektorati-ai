import { Crosshair, MapPin, Route, Search, X } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '../../components/ui'
import { KOMUNA_ZOOM } from './constants'
import { insideMunicipality, komuna, nearest, searchPlaces } from './geo'
import { MapLoading, MapProblem } from './MapProblem'
import MapView from './MapView'
import { firstProblem } from './problem'
import { usePlaces } from './usePlaces'

/* "Shëno vendin në hartë" (STEP 32): the citizen form's optional pin. Loaded only when a
   citizen opens it (MapLibre is not part of the form's own code). Everything is local: the
   search runs over the app's list of villages and streets, the nearest place is computed in the
   browser, and only the browser's own GPS is asked for "Përdor vendndodhjen time". */

const NO_VILLAGES = { counts: {}, ranges: [], classOf: () => 0 }
const PICK_ZOOM = 16

function placeText(t, place) {
  if (!place?.fshati) return ''
  return place.rruga ? t('map.picker.near', { street: place.rruga, village: place.fshati }) : place.fshati
}

/** The modal: a draggable pin on the map, the search, GPS, the nearest place, Konfirmo vendin. */
export function PickerModal({ value, onConfirm, onClose }) {
  const { t } = useTranslation()
  const { places, problem: placesProblem, retry: retryPlaces } = usePlaces()
  const [mapStatus, setMapStatus] = useState('loading')
  const [attempt, setAttempt] = useState(0)
  const problem = firstProblem(placesProblem, mapStatus)
  const map = useRef(null)
  const dialog = useRef(null)
  const [chosen, setPoint] = useState(value)
  // the pin starts on the chosen place, else on the municipality building (STEP 37)
  const point = useMemo(() => chosen ?? komuna(places), [chosen, places])
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [gps, setGps] = useState('') // '' | 'busy' | an error key
  const label = useCallback((key, params) => t(`map.${key}`, params), [t])

  useEffect(() => {
    const onKey = (event) => event.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])
  useEffect(() => {
    dialog.current?.querySelector('input')?.focus()
  }, [places])

  const inside = places && point ? insideMunicipality(places, point.lng, point.lat) : false
  const near = useMemo(() => (places && point && inside ? nearest(places, point.lng, point.lat) : null), [places, point, inside])

  function moveTo(lng, lat, fly = true) {
    setPoint({ lng, lat })
    if (fly) map.current?.flyTo({ lng, lat }, PICK_ZOOM)
  }

  function choose(result) {
    setQuery(result.emri)
    setResults([])
    moveTo(result.qendra[0], result.qendra[1])
  }

  function useMyLocation() {
    if (!navigator.geolocation) {
      setGps('map.picker.gpsUnavailable')
      return
    }
    setGps('busy')
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setGps(insideMunicipality(places, coords.longitude, coords.latitude) ? '' : 'map.picker.gpsOutside')
        moveTo(coords.longitude, coords.latitude)
      },
      (failure) => setGps(failure.code === 1 ? 'map.picker.gpsDenied' : 'map.picker.gpsUnavailable'),
      // always a fresh position: pressing it again after moving must not give the old place
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 },
    )
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 md:px-4" onMouseDown={onClose}>
      <div
        ref={dialog}
        role="dialog"
        aria-modal="true"
        aria-labelledby="picker-title"
        data-testid="picker"
        onMouseDown={(event) => event.stopPropagation()}
        className="flex h-full w-full flex-col overflow-hidden bg-surface shadow-xl md:h-[600px] md:max-h-[calc(100dvh-32px)] md:max-w-[720px] md:rounded-card-lg md:border md:border-line"
      >
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
          <h2 id="picker-title" className="text-card-title font-bold text-ink">{t('map.picker.title')}</h2>
          <button type="button" onClick={onClose} aria-label={t('common.close')} className="rounded-sm p-1.5 text-ink-2 hover:bg-neutral-tint" data-testid="picker-close">
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        <div className="relative border-b border-line px-4 py-2.5">
          <Search size={16} className="pointer-events-none absolute top-1/2 left-7 -translate-y-1/2 text-ink-3" aria-hidden="true" />
          <input
            type="search"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value)
              setResults(searchPlaces(places, event.target.value))
            }}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && results[0]) {
                event.preventDefault()
                choose(results[0])
              }
            }}
            placeholder={t('map.picker.search')}
            aria-label={t('map.picker.search')}
            role="combobox"
            aria-expanded={results.length > 0}
            aria-controls="picker-results"
            className="w-full rounded-sm border border-line py-2 pr-3 pl-9 text-body text-ink focus:border-primary focus:outline-none"
            data-testid="picker-search"
          />
          {results.length > 0 && (
            <ul id="picker-results" role="listbox" className="absolute inset-x-4 top-full z-10 mt-1 max-h-64 overflow-y-auto rounded-sm border border-line bg-surface py-1 shadow-lg" data-testid="picker-results">
              {results.map((result) => (
                <li key={`${result.kind}-${result.emri}-${result.fshati}`} role="option" aria-selected="false">
                  <button type="button" onClick={() => choose(result)} className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-meta hover:bg-neutral-tint">
                    {result.kind === 'rruga' ? <Route size={15} className="text-ink-3" aria-hidden="true" /> : <MapPin size={15} className="text-primary" aria-hidden="true" />}
                    <span className="font-semibold text-ink">{result.emri}</span>
                    {result.fshati && <span className="text-ink-2">{result.fshati}</span>}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="relative min-h-0 flex-1">
          {problem ? (
            <MapProblem
              problem={problem}
              onRetry={() => {
                if (placesProblem) retryPlaces()
                setMapStatus('loading')
                setAttempt((value) => value + 1)
              }}
            />
          ) : mapStatus === 'loading' && <MapLoading />}
          {places && point && (
            <MapView
              key={attempt}
              ref={map}
              onStatus={setMapStatus}
              places={places}
              cases={[]}
              mode="pikat"
              theme="light"
              villages={NO_VILLAGES}
              label={label}
              start={{ center: [point.lng, point.lat], zoom: value ? PICK_ZOOM : KOMUNA_ZOOM }}
              pin={point}
              pinDraggable
              onPin={(at) => setPoint({ lng: at.lng, lat: at.lat })}
              placing
              onPlace={(at) => moveTo(at.lng, at.lat, false)}
            />
          )}
        </div>

        <div className="flex min-h-[52px] flex-col justify-center gap-1 border-t border-line px-4 py-2" aria-live="polite">
          {places && point && !inside ? (
            <p className="text-meta font-semibold text-danger" data-testid="picker-outside">{t('map.picker.outside')}</p>
          ) : (
            <p className="text-meta text-ink-2" data-testid="picker-near">
              {near ? <><span>{t('map.picker.nearLabel')}</span> <b className="text-ink">{placeText(t, near)}</b></> : t('map.picker.drag')}
            </p>
          )}
          {gps && gps !== 'busy' && <p className="text-caption text-danger" data-testid="picker-gps-error">{t(gps)}</p>}
        </div>

        <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-4 py-3">
          <Button variant="secondary" onClick={useMyLocation} disabled={!places || gps === 'busy'} data-testid="picker-gps">
            <Crosshair size={16} aria-hidden="true" /> {gps === 'busy' ? t('map.picker.gpsBusy') : t('map.picker.gps')}
          </Button>
          <div className="flex gap-2">
            <Button variant="secondary" onClick={onClose} data-testid="picker-cancel">{t('common.cancel')}</Button>
            <Button onClick={() => onConfirm({ ...point, ...near })} disabled={!inside} data-testid="picker-confirm">
              {t('map.picker.confirm')}
            </Button>
          </div>
        </footer>
      </div>
    </div>
  )
}

/** The chosen place on the form: a small still map with the pin, the nearest place, Ndrysho / Hiq. */
export function PickerPreview({ value, onChange, onRemove }) {
  const { t } = useTranslation()
  const { places, problem: placesProblem, retry: retryPlaces } = usePlaces()
  const [mapStatus, setMapStatus] = useState('loading')
  const [attempt, setAttempt] = useState(0)
  const problem = firstProblem(placesProblem, mapStatus)
  const label = useCallback((key, params) => t(`map.${key}`, params), [t])
  return (
    <div className="overflow-hidden rounded-sm border border-line bg-surface" data-testid="picker-preview">
      <div className="relative h-[140px]">
        {problem ? (
          <MapProblem
            problem={problem}
            compact
            onRetry={() => {
              if (placesProblem) retryPlaces()
              setMapStatus('loading')
              setAttempt((count) => count + 1)
            }}
          />
        ) : mapStatus === 'loading' && <MapLoading />}
        {places && (
          <MapView
            key={`${attempt}-${value.lng},${value.lat}`}
            onStatus={setMapStatus}
            places={places}
            cases={[]}
            mode="pikat"
            theme="light"
            villages={NO_VILLAGES}
            label={label}
            interactive={false}
            start={{ center: [value.lng, value.lat], zoom: 15.5 }}
            pin={value}
          />
        )}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-3 py-2">
        <span className="flex min-w-0 items-center gap-1.5 text-meta text-ink" data-testid="picker-preview-text">
          <MapPin size={15} className="shrink-0 text-primary" aria-hidden="true" />
          <span className="truncate">{placeText(t, value) || t('map.picker.chosen')}</span>
        </span>
        <span className="flex gap-1.5">
          <Button variant="secondary" size="sm" onClick={onChange} data-testid="picker-change">{t('form.mapPickChange')}</Button>
          <Button variant="secondary" size="sm" onClick={onRemove} data-testid="picker-remove">{t('form.mapPickRemove')}</Button>
        </span>
      </div>
    </div>
  )
}
