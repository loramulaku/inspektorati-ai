import { MapPin, Route, Search as SearchIcon } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import SearchBox from '../../components/SearchBox'
import { subcategoryText } from './format'
import { findPlaces } from './placeSearch'

/* The map's search (STEP 39): the cases come filtered by the server (GET /harta/rastet?q=, the same search as
   "Caktimi i rasteve"), so the list and the map show only the results; the villages and streets are found in
   the places the page already has. The box lists both: a case flies the map there and opens its details, a
   place flies there. The text is kept in the URL (?q=). */

const SHOWN = 6

export default function MapSearch({ query, onSearch, cases, places, loading, onCase, onPlace, className = '' }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const box = useRef(null)
  const found = useMemo(() => findPlaces(places, query, SHOWN), [places, query])
  const hits = query && cases ? cases.slice(0, SHOWN) : []

  useEffect(() => {
    if (!open) return undefined
    const close = (event) => !box.current?.contains(event.target) && setOpen(false)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [open])

  const choose = (run) => {
    setOpen(false)
    run()
  }

  return (
    <div
      ref={box}
      className={`relative z-30 ${className}`}
      onFocus={() => setOpen(true)}
      onKeyDown={(event) => event.key === 'Escape' && setOpen(false)}
    >
      <SearchBox
        value={query}
        onSearch={(text) => {
          onSearch(text)
          setOpen(Boolean(text))
        }}
        placeholder={t('map.search.placeholder')}
        label={t('map.search.label')}
        testid="harta-kerko"
        // a combobox whose popup holds buttons (cases, places): a dialog, not a listbox (axe: aria-expanded
        // is allowed only with a role that has it)
        role="combobox"
        aria-haspopup="dialog"
        aria-expanded={open && Boolean(query)}
        aria-controls="harta-kerko-lista"
      />
      {open && query && (
        <div id="harta-kerko-lista" role="dialog" aria-label={t('map.search.label')} className="absolute top-full right-0 left-0 mt-1.5 max-h-[60vh] overflow-auto rounded-card border border-line bg-surface py-1.5 shadow-xl max-md:fixed max-md:inset-x-2 max-md:top-[7.5rem]" data-testid="harta-kerko-lista">
          <p className="px-3.5 pt-1 pb-1 text-caption font-semibold tracking-wide text-ink-2 uppercase">
            {t('map.search.cases')} {cases ? `(${cases.length})` : ''}
          </p>
          {loading && !hits.length && <p className="px-3.5 py-2 text-meta text-ink-2">{t('common.loading')}</p>}
          {!loading && cases && cases.length === 0 && (
            <p className="px-3.5 py-2 text-meta text-ink-2" data-testid="harta-pa-raste">
              {t('map.search.noCases')}
            </p>
          )}
          <ul>
            {hits.map((c) => (
              <li key={c.id}>
                <button
                  type="button"
                  onClick={() => choose(() => onCase(c))}
                  className="flex w-full items-center gap-2.5 px-3.5 py-2 text-left hover:bg-sunken focus-visible:bg-sunken"
                  data-testid="harta-rezultat-rast"
                  data-id={c.id}
                >
                  <SearchIcon size={14} className="shrink-0 text-ink-3" aria-hidden="true" />
                  <span className="min-w-0 flex-1 truncate text-meta text-ink">
                    <span className="font-bold">#{c.numri}</span> · {subcategoryText(t, c.nenkategoria)}
                    {c.vendbanimi ? ` · ${c.vendbanimi}` : ''}
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {cases && cases.length > SHOWN && <p className="px-3.5 py-1 text-caption text-ink-2">{t('map.search.more', { count: cases.length - SHOWN })}</p>}
          {found.length > 0 && (
            <>
              <p className="mt-1 border-t border-line px-3.5 pt-2 pb-1 text-caption font-semibold tracking-wide text-ink-2 uppercase">{t('map.search.places')}</p>
              <ul>
                {found.map((place) => (
                  <li key={`${place.kind}-${place.name}-${place.village ?? ''}`}>
                    <button
                      type="button"
                      onClick={() => choose(() => onPlace(place))}
                      className="flex w-full items-center gap-2.5 px-3.5 py-2 text-left hover:bg-sunken focus-visible:bg-sunken"
                      data-testid="harta-rezultat-vend"
                      data-kind={place.kind}
                      data-name={place.name}
                    >
                      {place.kind === 'fshat' ? <MapPin size={14} className="shrink-0 text-primary" aria-hidden="true" /> : <Route size={14} className="shrink-0 text-primary" aria-hidden="true" />}
                      <span className="min-w-0 flex-1 truncate text-meta text-ink">
                        {place.name}
                        <span className="text-ink-2">
                          {' · '}
                          {place.kind === 'fshat' ? t('map.search.village') : t('map.search.street')}
                          {place.village ? ` · ${place.village}` : ''}
                        </span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
    </div>
  )
}
