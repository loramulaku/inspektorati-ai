import { useTranslation } from 'react-i18next'
import { Field, Input, Select } from '../../components/ui'
import { years } from './helpers'

/* The period of a report: any day of a week (weekly), a year + half (six-month) or a year (annual).
   value = { day, year, half }; the server turns it into the period. */
export default function PeriodPicker({ kind, value, onChange, today, idPrefix = 'periudha' }) {
  const { t } = useTranslation()
  const set = (part) => onChange({ ...value, ...part })

  if (kind === 'javor') {
    return (
      <Field label={t('reports.weekDay')} htmlFor={`${idPrefix}-dita`}>
        <Input id={`${idPrefix}-dita`} type="date" value={value.day} max={today} onChange={(event) => event.target.value && set({ day: event.target.value })} />
      </Field>
    )
  }
  return (
    <div className="flex flex-wrap gap-3">
      <Field label={t('reports.year')} htmlFor={`${idPrefix}-viti`}>
        <Select id={`${idPrefix}-viti`} value={value.year} onChange={(event) => set({ year: Number(event.target.value) })} className="min-w-[120px]">
          {years(today).map((year) => (
            <option key={year} value={year}>
              {year}
            </option>
          ))}
        </Select>
      </Field>
      {kind === 'gjashtemujor' && (
        <Field label={t('reports.half')} htmlFor={`${idPrefix}-gjysma`}>
          <Select id={`${idPrefix}-gjysma`} value={value.half} onChange={(event) => set({ half: event.target.value })} className="min-w-[200px]">
            <option value="h1">{t('reports.halves.h1')}</option>
            <option value="h2">{t('reports.halves.h2')}</option>
          </Select>
        </Field>
      )}
    </div>
  )
}
