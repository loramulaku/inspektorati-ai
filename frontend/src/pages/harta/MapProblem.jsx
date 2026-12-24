import { MapPinOff, RotateCw } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Button, Loading } from '../../components/ui'

/** Over the map: why it did not load, in words, and "Provo përsëri" (not for a missing WebGL:
    trying again cannot help there). `compact` for the small maps (the mini-map, the preview). */
export function MapProblem({ problem, onRetry, compact = false }) {
  const { t } = useTranslation()
  return (
    <div
      role="alert"
      className="absolute inset-0 z-20 flex items-center justify-center bg-page/95 p-4"
      data-testid="map-error"
      data-problem={problem}
    >
      <div className={`flex max-w-[440px] flex-col items-center text-center ${compact ? 'gap-2' : 'gap-3'}`}>
        {!compact && (
          <span className="flex h-10 w-10 items-center justify-center rounded-full bg-danger-bg text-danger">
            <MapPinOff size={20} aria-hidden="true" />
          </span>
        )}
        {!compact && <p className="text-body font-bold text-ink">{t('map.problem.title')}</p>}
        <p className={`${compact ? 'text-caption' : 'text-meta'} text-ink-2`} data-testid="map-error-text">{t(`map.problem.${problem}`)}</p>
        {onRetry && problem !== 'webgl' && (
          <Button size="sm" variant={compact ? 'secondary' : 'primary'} onClick={onRetry} data-testid="map-retry">
            <RotateCw size={15} aria-hidden="true" /> {t('map.problem.retry')}
          </Button>
        )}
      </div>
    </div>
  )
}

/** Over the map while it starts (it never blocks the map). */
export function MapLoading() {
  return (
    <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center" data-testid="map-loading">
      <Loading className="rounded-pill bg-surface/95 px-3 shadow-[0_4px_14px_rgba(15,23,42,0.12)]" />
    </div>
  )
}
