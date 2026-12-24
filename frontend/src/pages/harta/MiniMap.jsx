import { MapPinned, Move } from 'lucide-react'
import { useCallback, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from '../../api/client'
import { Button, Card } from '../../components/ui'
import { useToast } from '../../components/Toast'
import { subcategoryKey } from './constants'
import DirectionsButton from './Directions'
import { insideMunicipality, komuna, nearest } from './geo'
import { locationSource, subcategoryText } from './format'
import { MapLoading, MapProblem } from './MapProblem'
import MapView from './MapView'
import { firstProblem, needsReload } from './problem'
import { usePlaces } from './usePlaces'

/* The case page's mini-map (STEP 32): the case's marker (dashed when the point is approximate),
   "Hap në hartë" (the staff map with this case selected) and "Hap në Google Maps" (STEP 37: the route
   from the municipality building; disabled, with the reason, when the case has no location).
   The view shows both the municipality building and the case. Google Maps is the only link that
   leaves the app, and only when it is clicked.
   STEP 33: where the point came from and how exact it is; the director and the case's primary
   inspector (detail.mund_korrigjoj_vendin) correct it by dragging the pin, or place a case that
   has none. onLocated(vendndodhja) gets the saved point. */

const NO_VILLAGES = { counts: {}, ranges: [], classOf: () => 0 }

/** The first view of a case's mini-map: the municipality building and the case, both in sight. */
function komunaAndCase(places, point) {
  const seat = komuna(places)
  const lng = [seat.lng, point.lng]
  const lat = [seat.lat, point.lat]
  return { bounds: [[Math.min(...lng), Math.min(...lat)], [Math.max(...lng), Math.max(...lat)]], maxZoom: point.perafert ? 14.5 : 15.5 }
}

export default function MiniMap({ detail, onLocated }) {
  const { t } = useTranslation()
  const toast = useToast()
  const { places, problem: placesProblem, retry: retryPlaces } = usePlaces()
  const [mapStatus, setMapStatus] = useState('loading')
  const [attempt, setAttempt] = useState(0)
  const problem = firstProblem(placesProblem, mapStatus)
  const point = detail.vendndodhja
  const [editing, setEditing] = useState(null) // the pin {lng, lat} while correcting
  const [state, setState] = useState({ saving: false, error: '' })
  const label = useCallback((key, params) => t(`map.${key}`, params), [t])
  const cases = useMemo(
    () => (point && !editing ? [{ id: detail.id, numri: detail.numri_gjurmimit, status: detail.status, nenkategoria: subcategoryKey(detail.kategoria), ...point }] : []),
    [detail.id, detail.numri_gjurmimit, detail.status, detail.kategoria, point, editing],
  )
  const describe = useCallback(
    (c) => [[`#${c.numri}`, 'harta-tooltip-title'], [subcategoryText(t, c.nenkategoria)]],
    [t],
  )

  function retry() {
    if (needsReload(mapStatus)) {
      window.location.reload()
      return
    }
    if (placesProblem) retryPlaces()
    setMapStatus('loading')
    setAttempt((value) => value + 1)
  }

  function startEditing() {
    const seat = komuna(places)
    setEditing(point ? { lng: point.lng, lat: point.lat } : { lng: seat.lng, lat: seat.lat })
    setState({ saving: false, error: '' })
  }

  async function save() {
    setState({ saving: true, error: '' })
    try {
      const { data } = await api.put(`/harta/rastet/${detail.id}/vendndodhja`, { lat: editing.lat, lng: editing.lng })
      setEditing(null)
      setState({ saving: false, error: '' })
      onLocated?.(data)
      toast(t('map.correct.saved'))
    } catch (err) {
      const code = err.response?.data?.code
      setState({ saving: false, error: t(code ? `errors.${code}` : 'errors.generic') })
    }
  }

  const inside = editing && places ? insideMunicipality(places, editing.lng, editing.lat) : true
  const near = editing && places && inside ? nearest(places, editing.lng, editing.lat) : null
  const move = (at) => setEditing({ lng: at.lng, lat: at.lat })
  const showMap = point || editing

  return (
    <Card data-testid="mini-map">
      <div className="flex items-center justify-between gap-2">
        <span className="text-eyebrow font-semibold text-ink-2 uppercase">{t('map.mini.title')}</span>
        {point?.vendbanimi && !editing && <span className="text-meta font-semibold text-ink" data-testid="mini-map-place">{point.vendbanimi}</span>}
      </div>
      {!showMap ? (
        <p className="text-meta text-ink-2" data-testid="mini-map-none">{t('map.mini.none')}</p>
      ) : (
        <div className="relative h-[200px] overflow-hidden rounded-sm border border-line">
          {problem ? <MapProblem problem={problem} onRetry={retry} compact /> : mapStatus === 'loading' && <MapLoading />}
          {places && (
            <MapView
              key={`${attempt}-${editing ? 'edit' : `view-${point.lat},${point.lng}`}`} // a new point (an analysis, a correction): a new view
              onStatus={setMapStatus}
              places={places}
              cases={cases}
              mode="pikat"
              theme="light"
              villages={NO_VILLAGES}
              describe={describe}
              label={label}
              interactive={Boolean(editing)}
              placing={Boolean(editing)}
              onPlace={move}
              pin={editing}
              pinDraggable
              onPin={move}
              start={editing
                ? { center: [editing.lng, editing.lat], zoom: 15.5 }
                : komunaAndCase(places, point)}
            />
          )}
        </div>
      )}
      {point && !editing && (
        <p className="text-caption text-ink-2" data-testid="mini-map-source">
          <span className="font-semibold text-ink">{t('map.source.label')}:</span> {locationSource(t, point)}
        </p>
      )}
      {point?.perafert && !editing && <p className="text-caption text-ink-2" data-testid="mini-map-approximate">{t('map.mini.approximate')}</p>}
      {editing ? (
        <div className="flex flex-col gap-2" role="status" data-testid="mini-map-editing">
          <span className={`text-caption ${inside ? 'text-ink-2' : 'font-semibold text-danger'}`} data-testid="mini-map-near">
            {!inside ? t('map.picker.outside') : near?.rruga ? t('map.picker.near', { street: near.rruga, village: near.fshati }) : (near?.fshati ?? t('map.correct.hint'))}
          </span>
          {state.error && <span className="text-caption font-semibold text-danger">{state.error}</span>}
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" onClick={() => setEditing(null)} data-testid="mini-map-cancel">{t('common.cancel')}</Button>
            <Button size="sm" onClick={save} disabled={!inside || state.saving} data-testid="mini-map-save">
              {state.saving ? t('common.saving') : t('map.correct.save')}
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          {point && (
            <Button variant="secondary" size="sm" to={`/harta?rasti=${detail.id}`} data-testid="mini-map-open">
              <MapPinned size={15} aria-hidden="true" /> {t('map.mini.open')}
            </Button>
          )}
          <DirectionsButton places={places} point={point} testid="mini-map-navigate" />
          {detail.mund_korrigjoj_vendin && places && (
            <Button variant="secondary" size="sm" onClick={startEditing} data-testid="mini-map-correct">
              <Move size={15} aria-hidden="true" /> {t(point ? 'map.correct.button' : 'map.correct.place')}
            </Button>
          )}
        </div>
      )}
    </Card>
  )
}
