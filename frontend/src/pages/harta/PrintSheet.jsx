import { useTranslation } from 'react-i18next'
import { dateTime } from '../../utils/date'
import { filterWords } from './format'
import { LegendContent } from './parts'

/* "Printo hartën" (STEP 32): an A4 landscape page with the title, the date and time, the active
   filters in words, the map as an image (the map's canvas, captured right after a frame), the
   legend and the attribution. Hidden on the screen; when printing it is the only thing shown. */

export default function PrintSheet({ image, printedAt, filters, inspectors, mode, ranges, total }) {
  const { t } = useTranslation()
  const words = filterWords(t, filters, inspectors)
  return (
    <div className="harta-print hidden print:block" data-testid="print-sheet">
      <header className="mb-3 flex items-end justify-between border-b border-line pb-2">
        <div>
          <h1 className="text-[20px] font-bold text-ink">{t('map.title')}</h1>
          <p className="text-[12px] text-ink-2">{t('map.print.municipality')}</p>
        </div>
        <p className="text-[12px] text-ink-2" data-testid="print-date">{t('map.print.printed', { when: dateTime(printedAt) })}</p>
      </header>
      <p className="mb-2 text-[12px] text-ink" data-testid="print-filters">
        <b>{t('map.print.filters')}:</b> {words.length ? words.join(' · ') : t('map.print.noFilters')} · {t('map.print.total', { count: total })}
      </p>
      <div className="flex gap-4">
        {image && <img src={image} alt={t('map.print.image')} className="harta-print-map min-w-0 flex-1 border border-line object-contain" data-testid="print-image" />}
        <div className="w-[250px] shrink-0 text-[11px]">
          <LegendContent mode={mode} ranges={ranges} allIcons />
        </div>
      </div>
      <p className="mt-2 text-[10px] text-ink-2">© OpenStreetMap contributors · Protomaps</p>
    </div>
  )
}
