import { Navigation } from 'lucide-react'
import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '../../components/ui'
import { directionsUrl } from './format'
import { komuna } from './geo'

/* "Hap në Google Maps" (STEP 37): the route from the municipality building to the case, the same
   button everywhere (the case's mini-map, the map's case panel, the procesverbal). Google Maps is
   only opened by the click: nothing leaves the app before that. A case without a location gets the
   button disabled, with the reason as its tooltip and for a screen reader (aria-disabled keeps it
   focusable, so the reason can be heard). The origin is the municipality building of the map data
   (places), or `origin` {emri, qendra} as an API answer gives it (the procesverbal). */

export default function DirectionsButton({ places, origin: given, point, size = 'sm', variant = 'secondary', full = false, testid = 'directions' }) {
  const { t } = useTranslation()
  const reasonId = useId()
  const origin = komuna(given ? { komuna: given } : places)
  const url = point && origin ? directionsUrl(origin, point) : null
  const reason = !point ? t('map.directions.none') : t('map.directions.loading')
  return (
    <span className={full ? 'flex w-full' : 'inline-flex'} title={url ? t('map.directions.hint', { from: origin.emri }) : reason}>
      <Button
        variant={variant}
        size={size}
        className={`${full ? 'w-full' : ''} aria-disabled:cursor-not-allowed aria-disabled:opacity-50`}
        aria-disabled={url ? undefined : true}
        aria-describedby={url ? undefined : reasonId}
        onClick={() => url && window.open(url, '_blank', 'noopener,noreferrer')}
        data-testid={testid}
        data-href={url ?? undefined}
      >
        <Navigation size={15} aria-hidden="true" /> {t('map.directions.open')}
      </Button>
      {!url && <span id={reasonId} className="sr-only">{reason}</span>}
    </span>
  )
}
