import { useTranslation } from 'react-i18next'
import { Card, Field, Input, Select } from '../../components/ui'
import { RESULTS } from './helpers'

/** The register's filters (period, type, result, within the deadline): the same on both pages. */
export default function Filtrat({ filters, set, types, children }) {
  const { t } = useTranslation()
  return (
    <Card data-testid="evidenca-filters" className="print:hidden">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {children}
        <Field label={t('register.from')} htmlFor="f-nga">
          <Input id="f-nga" type="date" value={filters.nga} onChange={set('nga')} />
        </Field>
        <Field label={t('register.to')} htmlFor="f-deri">
          <Input id="f-deri" type="date" value={filters.deri} onChange={set('deri')} />
        </Field>
        <Field label={t('register.type')} htmlFor="f-lloji">
          <Select id="f-lloji" value={filters.lloji} onChange={set('lloji')}>
            <option value="">{t('register.allTypes')}</option>
            {types.map((type) => (
              <option key={type.id} value={type.id}>
                {type.emri}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t('register.result')} htmlFor="f-statusi">
          <Select id="f-statusi" value={filters.statusi} onChange={set('statusi')}>
            <option value="">{t('register.allResults')}</option>
            {RESULTS.map((result) => (
              <option key={result} value={result}>
                {t(`results.${result}`)}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t('register.within')} htmlFor="f-brenda">
          <Select id="f-brenda" value={filters.brenda_afatit} onChange={set('brenda_afatit')}>
            <option value="">{t('register.all')}</option>
            <option value="po">{t('register.yes')}</option>
            <option value="jo">{t('register.no')}</option>
          </Select>
        </Field>
      </div>
    </Card>
  )
}
