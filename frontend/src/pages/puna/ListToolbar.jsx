import { FilterX } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router-dom'
import SearchBox from '../../components/SearchBox'
import { Button, Input, Select } from '../../components/ui'
import { hasFilters, readFilters, withFilter, withoutFilters } from './filters'

/* The search and filters of a work list (STEP 40), kept in the URL. `selects`: [{ key, label, options:
   [{ value, label }] }]; `dates`: show "Nga" / "Deri". Every change replaces the URL entry (no history per key). */

export default function ListToolbar({ placeholder, selects = [], dates = false, children }) {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const filters = readFilters(params)
  const set = (key, value) => setParams((current) => withFilter(current, key, value), { replace: true })

  return (
    <div className="flex flex-wrap items-end gap-2" data-testid="filtrat">
      <SearchBox value={filters.q} onSearch={(text) => set('q', text.trim())} placeholder={placeholder} label={placeholder} className="w-full sm:w-[300px]" />
      {selects.map((select) => (
        <label key={select.key} className="flex flex-col gap-1 text-caption font-semibold text-ink-2">
          {select.label}
          <Select value={filters[select.key]} onChange={(event) => set(select.key, event.target.value)} className="min-w-[160px] py-2" data-testid={`filtri-${select.key}`}>
            <option value="">{t('work.filters.all')}</option>
            {select.options.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </Select>
        </label>
      ))}
      {dates && (
        // the two dates wrap together, never "Deri" alone on a line
        <div className="flex items-end gap-2" data-testid="filtri-datat">
          <label className="flex flex-col gap-1 text-caption font-semibold text-ink-2">
            {t('work.filters.from')}
            <Input type="date" value={filters.nga} max={filters.deri || undefined} onChange={(event) => set('nga', event.target.value)} className="py-2" data-testid="filtri-nga" />
          </label>
          <label className="flex flex-col gap-1 text-caption font-semibold text-ink-2">
            {t('work.filters.to')}
            <Input type="date" value={filters.deri} min={filters.nga || undefined} onChange={(event) => set('deri', event.target.value)} className="py-2" data-testid="filtri-deri" />
          </label>
        </div>
      )}
      {hasFilters(filters) && (
        <Button variant="secondary" size="sm" onClick={() => setParams((current) => withoutFilters(current), { replace: true })} data-testid="pastro-filtrat">
          <FilterX size={14} aria-hidden="true" />
          {t('work.filters.clear')}
        </Button>
      )}
      {children}
    </div>
  )
}

/** The tabs of a list (?tab=), each with its count. */
export function ListTabs({ tabs, active, counts, label }) {
  const [, setParams] = useSearchParams()
  return (
    <div role="tablist" className="flex flex-wrap gap-1.5" data-testid="tabs">
      {tabs.map((tab) => (
        <button
          key={tab.key}
          type="button"
          role="tab"
          aria-selected={active === tab.key}
          onClick={() => setParams((current) => {
            const next = new URLSearchParams(current)
            next.set('tab', tab.key) // the filters stay
            return next
          }, { replace: true })}
          data-tab={tab.key}
          className={`rounded-pill px-4 py-2 text-meta font-semibold ${active === tab.key ? 'bg-primary text-white' : 'border border-line bg-surface text-ink-2 hover:bg-sunken'}`}
        >
          {label(tab.key)} <span data-testid={`numri-${tab.key}`}>({counts[tab.key] ?? 0})</span>
        </button>
      ))}
    </div>
  )
}
