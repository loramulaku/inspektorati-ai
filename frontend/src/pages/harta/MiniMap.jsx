import { MapPinned, Navigation } from 'lucide-react'
import { useCallback, useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { Alert, Button, Card, Loading } from '../../components/ui'
import { subcategoryKey } from './constants'
import { navigationUrl, subcategoryText } from './format'
import MapView from './MapView'
import { usePlaces } from './usePlaces'

/* The case page's mini-map (STEP 32): the case's marker (dashed when the point was found from the
   location text), "Hap në hartë" (the staff map with this case selected) and "Hap navigimin".
   Navigation is the only link that leaves the app, and only when it is clicked. */

const NO_VILLAGES = { counts: {}, ranges: [], classOf: () => 0 }

export default function MiniMap({ detail }) {
  const { t } = useTranslation()
  const { places, error } = usePlaces()
  const point = detail.vendndodhja
  const label = useCallback((key, params) => t(`map.${key}`, params), [t])
  const cases = useMemo(
    () => (point ? [{ id: detail.id, numri: detail.numri_gjurmimit, status: detail.status, nenkategoria: subcategoryKey(detail.kategoria), ...point }] : []),
    [detail.id, detail.numri_gjurmimit, detail.status, detail.kategoria, point],
  )
  const describe = useCallback(
    (c) => [[`#${c.numri}`, 'harta-tooltip-title'], [subcategoryText(t, c.nenkategoria)]],
    [t],
  )

  function navigate() {
    window.open(navigationUrl(point), '_blank', 'noopener,noreferrer')
  }

  return (
    <Card data-testid="mini-map">
      <div className="flex items-center justify-between gap-2">
        <span className="text-eyebrow font-semibold text-ink-2 uppercase">{t('map.mini.title')}</span>
        {point?.vendbanimi && <span className="text-meta font-semibold text-ink" data-testid="mini-map-place">{point.vendbanimi}</span>}
      </div>
      {!point ? (
        <p className="text-meta text-ink-2" data-testid="mini-map-none">{t('map.mini.none')}</p>
      ) : (
        <>
          <div className="h-[200px] overflow-hidden rounded-sm border border-line">
            {error && <Alert>{t('map.loadError')}</Alert>}
            {!places && !error && <Loading className="h-full" />}
            {places && (
              <MapView
                places={places}
                cases={cases}
                mode="pikat"
                theme="light"
                villages={NO_VILLAGES}
                describe={describe}
                label={label}
                interactive={false}
                start={{ center: [point.lng, point.lat], zoom: point.perafert ? 14.5 : 15.5 }}
              />
            )}
          </div>
          {point.perafert && <p className="text-caption text-ink-2" data-testid="mini-map-approximate">{t('map.mini.approximate')}</p>}
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" to={`/harta?rasti=${detail.id}`} data-testid="mini-map-open">
              <MapPinned size={15} aria-hidden="true" /> {t('map.mini.open')}
            </Button>
            <Button variant="secondary" size="sm" onClick={navigate} data-testid="mini-map-navigate">
              <Navigation size={15} aria-hidden="true" /> {t('map.mini.navigate')}
            </Button>
          </div>
        </>
      )}
    </Card>
  )
}
