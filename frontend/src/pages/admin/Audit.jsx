import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import AppShell from '../../components/AppShell'
import { TABLE } from '../../components/table'
import { Alert, Button, Card, EmptyState, Field, Input, Loading, Pill, Select, TableFrame } from '../../components/ui'
import { dateTime } from '../../utils/date'
import { fullName } from '../caktimi/helpers'
import { auditDetails, auditParams, pageCount } from './helpers'

/* "Auditimi" (admin, read-only): every recorded action, filterable by entity,
   action, user and date, newest first, 25 per page. */

const NO_FILTERS = { entiteti: '', veprimi: '', perdoruesi_id: '', nga: '', deri: '' }

export default function Audit() {
  const { t } = useTranslation()
  const [filters, setFilters] = useState(NO_FILTERS)
  const [page, setPage] = useState(1)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    api
      .get('/admin/audit', { params: auditParams(filters, page) })
      .then((response) => active && setData(response.data))
      .catch((err) => active && setError(errorMessage(err)))
    return () => {
      active = false
    }
  }, [filters, page])

  const set = (field) => (event) => {
    setPage(1)
    setFilters((current) => ({ ...current, [field]: event.target.value }))
  }
  const actionLabel = (code) => t(`auditActions.${code}`, { defaultValue: code })
  const entityLabel = (code) => (code ? t(`auditEntities.${code}`, { defaultValue: code }) : '—')
  const pages = data ? pageCount(data.total, data.per_page) : 1

  return (
    <AppShell section="nav.audit" title={t('audit.title')} subtitle={data ? t('audit.subtitle', { count: data.total }) : ''} fill="table">
      {error && <Alert>{error}</Alert>}
      <Card>
        <div className="grid gap-3.5 md:grid-cols-5" data-testid="filtrat">
          <Field label={t('audit.entity')} htmlFor="a-entiteti">
            <Select id="a-entiteti" value={filters.entiteti} onChange={set('entiteti')}>
              <option value="">{t('audit.all')}</option>
              {data?.filtrat.entitetet.map((code) => (
                <option key={code} value={code}>
                  {entityLabel(code)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('audit.action')} htmlFor="a-veprimi">
            <Select id="a-veprimi" value={filters.veprimi} onChange={set('veprimi')}>
              <option value="">{t('audit.all')}</option>
              {data?.filtrat.veprimet.map((code) => (
                <option key={code} value={code}>
                  {actionLabel(code)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('audit.user')} htmlFor="a-perdoruesi">
            <Select id="a-perdoruesi" value={filters.perdoruesi_id} onChange={set('perdoruesi_id')}>
              <option value="">{t('audit.all')}</option>
              {data?.filtrat.perdoruesit.map((user) => (
                <option key={user.id} value={user.id}>
                  {fullName(user)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('audit.from')} htmlFor="a-nga">
            <Input id="a-nga" type="date" value={filters.nga} onChange={set('nga')} />
          </Field>
          <Field label={t('audit.to')} htmlFor="a-deri">
            <Input id="a-deri" type="date" value={filters.deri} onChange={set('deri')} />
          </Field>
        </div>
        <div>
          <Button size="sm" variant="secondary" onClick={() => { setPage(1); setFilters(NO_FILTERS) }}>
            {t('audit.clear')}
          </Button>
        </div>
      </Card>

      <Card className={data?.rreshtat.length > 0 ? `${TABLE.card} ${TABLE.fitCard}` : ''} data-testid="audit-card">
        {!data && !error && <Loading />}
        {data?.rreshtat.length === 0 && <EmptyState title={t('audit.empty')} hint={t('audit.emptyHint')} />}
        {data?.rreshtat.length > 0 && (
          <TableFrame label={t('audit.title')} className={TABLE.fitFrame}>
            <table className={TABLE.table} data-testid="audit">
              <thead className={TABLE.head}>
                <tr className={TABLE.headRow}>
                  <th className={TABLE.th}>{t('audit.when')}</th>
                  <th className={TABLE.th}>{t('audit.user')}</th>
                  <th className={TABLE.th}>{t('audit.action')}</th>
                  <th className={TABLE.th}>
                    {t('audit.entity')} / {t('audit.case')}
                  </th>
                  <th className={TABLE.th}>{t('audit.details')}</th>
                </tr>
              </thead>
              <tbody>
                {data.rreshtat.map((row) => (
                  <tr key={row.id} className="align-top" data-veprimi={row.veprimi}>
                    <td className={`${TABLE.td} date text-meta text-ink-2`}>{dateTime(row.created_at)}</td>
                    <td className={`${TABLE.td} text-meta text-ink`}>
                      {row.perdoruesi ? fullName(row.perdoruesi) : <Pill tone="teal">{t('audit.system')}</Pill>}
                    </td>
                    <td className={`${TABLE.td} text-meta font-semibold text-ink`}>{actionLabel(row.veprimi)}</td>
                    <td className={`${TABLE.td} text-meta text-ink-2`}>
                      <div>{entityLabel(row.entiteti)}</div>
                      {row.numri_gjurmimit && <div className="date text-caption font-semibold text-ink">{row.numri_gjurmimit}</div>}
                    </td>
                    <td className={`${TABLE.td} wrap text-caption text-ink-2`} data-testid="detajet">
                      {auditDetails(t, row.vlera_re, row.entiteti).length === 0
                        ? '—'
                        : (
                          <dl className="grid gap-0.5">
                            {auditDetails(t, row.vlera_re, row.entiteti).map((item) => (
                              <div key={item.key} className="break-words">
                                {item.label && <dt className="inline font-semibold text-ink">{item.label}: </dt>}
                                <dd className="inline">{item.text}</dd>
                              </div>
                            ))}
                          </dl>
                        )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableFrame>
        )}
        {data && pages > 1 && (
          <div className="flex shrink-0 items-center justify-end gap-3 border-t border-table-edge px-5 py-2.5">
            <Button size="sm" variant="secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
              {t('audit.prev')}
            </Button>
            <span className="text-meta text-ink-2">{t('audit.page', { page, pages })}</span>
            <Button size="sm" variant="secondary" disabled={page >= pages} onClick={() => setPage((p) => p + 1)}>
              {t('audit.next')}
            </Button>
          </div>
        )}
      </Card>
    </AppShell>
  )
}
