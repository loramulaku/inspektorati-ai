import { BookMarked, MapPin, Pencil, Trash2 } from 'lucide-react'
import { lazy, useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import AppShell from '../../components/AppShell'
import LazyPart from '../../components/LazyPart'
import { TABLE } from '../../components/table'
import { Alert, Button, Card, EmptyState, IconButton, Input, Loading, TableFrame, useConfirm } from '../../components/ui'
import { useToast } from '../../components/Toast'
import { dateTime } from '../../utils/date'

/* "Vendet e mësuara" (STEP 33, director only): the location phrases the system learned from staff
   corrections (a phrase from a complaint → the place a director or primary inspector chose). The
   director edits a phrase or its place, or deletes it. Only new complaints are affected. */

const PickerModal = lazy(() => import('./Picker').then((module) => ({ default: module.PickerModal })))

function errorText(t, err) {
  const code = err.response?.data?.code
  return t(code ? `errors.${code}` : 'errors.generic')
}

export default function VendetEMesuara() {
  const { t } = useTranslation()
  const toast = useToast()
  const [ask, confirmDialog] = useConfirm()
  const [items, setItems] = useState(null)
  const [loadError, setLoadError] = useState('')
  const [editing, setEditing] = useState(null) // { id, fraza, point: {lng, lat, fshati?} | null }
  const [picking, setPicking] = useState(false)
  const [state, setState] = useState({ saving: false, error: '' })

  const load = useCallback(() => {
    api.get('/harta/vendet-e-mesuara')
      .then(({ data }) => setItems(data))
      .catch(() => setLoadError(t('map.learned.loadError')))
  }, [t])

  useEffect(() => { load() }, [load])

  function startEditing(item) {
    setEditing({ id: item.id, fraza: item.fraza, point: null })
    setState({ saving: false, error: '' })
  }

  async function save() {
    const body = { fraza: editing.fraza }
    if (editing.point) Object.assign(body, { lat: editing.point.lat, lng: editing.point.lng })
    setState({ saving: true, error: '' })
    try {
      const { data } = await api.patch(`/harta/vendet-e-mesuara/${editing.id}`, body)
      setItems((current) => current.map((item) => (item.id === data.id ? data : item)))
      setEditing(null)
      setState({ saving: false, error: '' })
      toast(t('map.learned.saved'))
    } catch (err) {
      setState({ saving: false, error: errorText(t, err) })
    }
  }

  async function remove(item) {
    const ok = await ask({
      title: t('map.learned.confirmTitle'),
      text: t('map.learned.confirmText', { fraza: item.fraza }),
      confirmLabel: t('map.learned.delete'),
    })
    if (!ok) return
    try {
      await api.delete(`/harta/vendet-e-mesuara/${item.id}`)
      setItems((current) => current.filter((other) => other.id !== item.id))
      toast(t('map.learned.deleted'))
    } catch (err) {
      setLoadError(errorText(t, err))
    }
  }

  const cell = `${TABLE.td} align-top text-meta`
  return (
    <AppShell
      title={t('map.learned.title')}
      subtitle={t('map.learned.subtitle')}
      back="/harta"
      crumbs={[{ key: 'nav.map', to: '/harta' }, { key: 'map.learned.title' }]}
      fill="table"
    >
      <p className="max-w-[760px] text-body text-ink-2">{t('map.learned.intro')}</p>
      {loadError && <Alert onClose={() => setLoadError('')}>{loadError}</Alert>}
      {!items && !loadError && <Loading className="mt-8" />}
      {items && items.length === 0 && (
        <EmptyState icon={BookMarked} title={t('map.learned.empty')} hint={t('map.learned.emptyHint')} testid="learned-empty" />
      )}
      {items && items.length > 0 && (
        <Card className={`${TABLE.card} ${TABLE.fitCard}`}>
          <TableFrame label={t('map.learned.title')} className={TABLE.fitFrame}>
          <table className={TABLE.table} data-testid="learned-list">
            <thead className={TABLE.head}>
              <tr className={TABLE.headRow}>
                <th className={TABLE.th}>{t('map.learned.phrase')}</th>
                <th className={TABLE.th}>{t('map.learned.place')}</th>
                <th className={TABLE.th}>{t('map.learned.who')}</th>
                <th className={TABLE.th}>{t('map.learned.when')}</th>
                <th className={TABLE.th}>{t('map.learned.case')}</th>
                <th className={`${TABLE.th} text-right`}>{t('map.learned.actions')}</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => {
                const open = editing?.id === item.id
                return (
                  <tr key={item.id} data-testid="learned-row">
                    <td className={cell}>
                      {open ? (
                        <Input
                          value={editing.fraza}
                          onChange={(event) => setEditing({ ...editing, fraza: event.target.value })}
                          aria-label={t('map.learned.phrase')}
                          maxLength={300}
                          data-testid="learned-phrase-input"
                        />
                      ) : (
                        <span className="font-semibold text-ink" data-testid="learned-phrase">“{item.fraza}”</span>
                      )}
                      {open && state.error && <p className="mt-1 text-caption font-semibold text-danger" data-testid="learned-error">{state.error}</p>}
                    </td>
                    <td className={cell}>
                      {open ? (
                        <div className="flex flex-col items-start gap-1.5">
                          <Button variant="secondary" size="sm" onClick={() => setPicking(true)} data-testid="learned-change-place">
                            <MapPin size={15} aria-hidden="true" /> {t('map.learned.changePlace')}
                          </Button>
                          {editing.point && (
                            <span className="text-caption text-ink-2" data-testid="learned-new-place">
                              {t('map.learned.placeChosen', { place: editing.point.rruga ? `${editing.point.rruga} · ${editing.point.fshati}` : editing.point.fshati })}
                            </span>
                          )}
                        </div>
                      ) : (
                        <span className="text-ink" data-testid="learned-place">{item.vendbanimi ?? '—'}</span>
                      )}
                    </td>
                    <td className={cell}>
                      <span className="text-ink">{item.krijuar_nga ?? '—'}</span>
                      {item.ndryshuar_nga && <span className="block text-caption text-ink-2">{t('map.learned.changedBy', { name: item.ndryshuar_nga })}</span>}
                    </td>
                    <td className={`${cell} date text-ink-2`}>{dateTime(item.updated_at ?? item.created_at)}</td>
                    <td className={cell}>
                      {item.kerkesa_id && item.numri ? (
                        <Link to={`/kerkesat/${item.kerkesa_id}/kategorizim`} className="font-semibold text-primary hover:underline">#{item.numri}</Link>
                      ) : '—'}
                    </td>
                    <td className={`${cell} pr-5 text-right`}>
                      {open ? (
                        <div className="flex justify-end gap-2">
                          <Button variant="secondary" size="sm" onClick={() => setEditing(null)} data-testid="learned-cancel">{t('common.cancel')}</Button>
                          <Button size="sm" onClick={save} disabled={state.saving || !editing.fraza.trim()} data-testid="learned-save">
                            {state.saving ? t('common.saving') : t('map.learned.save')}
                          </Button>
                        </div>
                      ) : (
                        <div className="flex justify-end gap-2">
                          <IconButton label={t('map.learned.edit')} onClick={() => startEditing(item)} disabled={Boolean(editing)} data-testid="learned-edit">
                            <Pencil size={16} aria-hidden="true" />
                          </IconButton>
                          <IconButton label={t('map.learned.delete')} onClick={() => remove(item)} disabled={Boolean(editing)} data-testid="learned-delete" className="hover:!bg-danger-bg hover:!text-danger">
                            <Trash2 size={16} aria-hidden="true" />
                          </IconButton>
                        </div>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          </TableFrame>
        </Card>
      )}
      {picking && editing && (
        <LazyPart fallback={null}>
          <PickerModal
            value={editing.point ?? (() => {
              const item = items.find((other) => other.id === editing.id)
              return item ? { lng: item.lng, lat: item.lat } : null
            })()}
            onConfirm={(point) => {
              setEditing((current) => ({ ...current, point }))
              setPicking(false)
            }}
            onClose={() => setPicking(false)}
          />
        </LazyPart>
      )}
      {confirmDialog}
    </AppShell>
  )
}
