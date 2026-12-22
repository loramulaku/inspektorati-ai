import { MapPin } from 'lucide-react'
import { lazy, useState } from 'react'
import { useTranslation } from 'react-i18next'
import LazyPart from '../../components/LazyPart'
import { Button, Loading } from '../../components/ui'

/* "Shëno vendin në hartë" on the citizen form (STEP 32): optional. The map itself (MapLibre and
   the tiles) is loaded only when the citizen opens it, so the form stays light. value is
   {lng, lat, fshati, rruga} or null. */

const PickerModal = lazy(() => import('../harta/Picker').then((m) => ({ default: m.PickerModal })))
const PickerPreview = lazy(() => import('../harta/Picker').then((m) => ({ default: m.PickerPreview })))

export default function MapPickField({ value, onChange, error }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  return (
    <div id="vendi" tabIndex={-1} className="flex flex-col gap-[7px] outline-none" data-testid="map-pick">
      <span className="text-meta font-semibold text-ink">
        {t('form.mapPickLabel')} <span className="font-normal text-ink-2">{t('common.optional')}</span>
      </span>
      {value ? (
        <LazyPart fallback={<Loading className="h-[180px]" />}>
          <PickerPreview value={value} onChange={() => setOpen(true)} onRemove={() => onChange(null)} />
        </LazyPart>
      ) : (
        <div>
          <Button variant="secondary" size="sm" onClick={() => setOpen(true)} data-testid="map-pick-open">
            <MapPin size={16} aria-hidden="true" /> {t('form.mapPick')}
          </Button>
        </div>
      )}
      {error ? (
        <p className="text-caption font-medium text-danger" data-testid="map-pick-error">{error}</p>
      ) : (
        <p className="text-caption text-ink-2">{t('form.mapPickHint')}</p>
      )}
      {open && (
        <LazyPart fallback={null}>
          <PickerModal
            value={value}
            onClose={() => setOpen(false)}
            onConfirm={(chosen) => {
              onChange(chosen)
              setOpen(false)
            }}
          />
        </LazyPart>
      )}
    </div>
  )
}
