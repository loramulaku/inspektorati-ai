import { MapPinOff, MapPinPlus, RotateCw, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Button } from '../../components/ui'
import { day, subcategoryText } from './format'

/* The director's "Pa vendndodhje" (STEP 32): the cases whose location text matched no village or
   street. Each can be put on the map by hand: placement mode, a click drops a draggable pin,
   "Ruaj vendin" saves it (exact, audited). */

/** The pill under the counts: "Pa vendndodhje (n)". */
export function UnlocatedPill({ count, onOpen }) {
  const { t } = useTranslation()
  if (!count) return null
  return (
    <button
      type="button"
      onClick={onOpen}
      className="flex shrink-0 items-center gap-1.5 rounded-pill border border-warning/40 bg-warning-bg px-3 py-1 text-caption font-semibold text-warning hover:border-warning"
      data-testid="unlocated-pill"
    >
      <MapPinOff size={14} aria-hidden="true" /> {t('map.unlocated.pill', { count })}
    </button>
  )
}

/** The list (the right panel on a computer, a sheet on a phone). items: null while loading, the
    cases, or {problem} when the list could not be loaded (with "Provo përsëri"). */
export function UnlocatedList({ items, onPlace, onClose, onRetry, header = true }) {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-0 flex-1 flex-col" data-testid="unlocated-list">
      {header && (
        <header className="flex items-center justify-between border-b border-line px-4 py-3">
          <span className="text-body font-bold text-ink">{t('map.unlocated.title')}</span>
          <button type="button" onClick={onClose} aria-label={t('common.close')} className="rounded-sm p-1 text-ink-2 hover:bg-neutral-tint" data-testid="unlocated-close">
            <X size={17} aria-hidden="true" />
          </button>
        </header>
      )}
      <p className="border-b border-line px-4 py-2.5 text-caption text-ink-2">{t('map.unlocated.hint')}</p>
      {items === null ? null : items.problem ? (
        <div className="flex flex-col items-start gap-2.5 px-4 py-5" role="alert" data-testid="unlocated-error">
          <p className="text-meta text-danger">{t('map.unlocated.loadError')} {t(`map.problem.${items.problem}`)}</p>
          {onRetry && (
            <Button variant="secondary" size="sm" onClick={onRetry} data-testid="unlocated-retry">
              <RotateCw size={15} aria-hidden="true" /> {t('map.problem.retry')}
            </Button>
          )}
        </div>
      ) : items.length === 0 ? (
        <p className="px-4 py-6 text-meta text-ink-2" data-testid="unlocated-empty">{t('map.unlocated.empty')}</p>
      ) : (
        <ul className="min-h-0 flex-1 divide-y divide-line overflow-y-auto">
          {items.map((item) => (
            <li key={item.id} className="flex flex-col gap-1.5 px-4 py-3" data-testid="unlocated-item" data-id={item.id}>
              <div className="flex items-center justify-between gap-2">
                <span className="text-meta font-bold text-ink">#{item.numri}</span>
                <span className="text-caption text-ink-2">{day(item.data)}</span>
              </div>
              <span className="text-caption text-ink-2">{subcategoryText(t, item.nenkategoria)}</span>
              <q className="text-meta text-ink">{item.lokacioni}</q>
              <div>
                <Button variant="secondary" size="sm" onClick={() => onPlace(item)} data-testid="unlocated-place">
                  <MapPinPlus size={15} aria-hidden="true" /> {t('map.unlocated.place')}
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/** The banner over the map while the director places a case. */
export function PlacementBar({ item, point, inside, near, saving, error, onSave, onCancel, title, hint }) {
  const { t } = useTranslation()
  let status = hint ?? t('map.unlocated.clickMap')
  if (point && !inside) status = t('map.picker.outside')
  else if (point && near) status = near.rruga ? t('map.picker.near', { street: near.rruga, village: near.fshati }) : near.fshati
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-card border border-line bg-surface px-4 py-2.5 shadow-[0_6px_18px_rgba(15,23,42,0.18)]" role="status" data-testid="placement-bar">
      <div className="flex min-w-0 flex-col">
        <span className="text-meta font-bold text-ink">{title ?? t('map.unlocated.placing', { numri: item.numri })}</span>
        <span className={`text-caption ${point && !inside ? 'font-semibold text-danger' : 'text-ink-2'}`} data-testid="placement-status">{status}</span>
        {error && <span className="text-caption font-semibold text-danger">{error}</span>}
      </div>
      <div className="ml-auto flex gap-2">
        <Button variant="secondary" size="sm" onClick={onCancel} data-testid="placement-cancel">{t('common.cancel')}</Button>
        <Button size="sm" onClick={onSave} disabled={!point || !inside || saving} data-testid="placement-save">
          {saving ? t('common.saving') : t('map.unlocated.save')}
        </Button>
      </div>
    </div>
  )
}
