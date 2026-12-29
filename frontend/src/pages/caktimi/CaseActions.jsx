import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { TABLE } from '../../components/table'
import { Alert, Button, EmptyState, Pill, ReasonDialog, TableFrame, useConfirm } from '../../components/ui'
import { dateTime } from '../../utils/date'
import { fullName, pickList } from './helpers'

/* Actions on an assigned case, used on "Caktimi i rasteve" and on the case screen.
   Director: "Ricakto" (POST /cakto with another inspector), "Anulo rastin";
   with a pending request: "Konfirmo anulimin" / "Refuzo".
   Inspector (own case): "Kërko anulim", then the "Anulim i kërkuar" badge. */

/** Radio list of inspectors + a confirm button ("Zgjidh tjetër" / "Ricakto"). */
export function InspectorPicker({ options, proposed, exclude, busy, confirmLabel, onPick, onCancel }) {
  const { t } = useTranslation()
  const [chosen, setChosen] = useState(null)
  const list = pickList(options, proposed).filter((i) => i.id !== exclude)
  return (
    <div className="flex flex-col gap-2.5 rounded-item bg-sunken p-3.5" data-testid="zgjidh-tjeter">
      <span className="text-meta font-semibold text-ink">{t('assignment.chooseInspector')}</span>
      <div role="radiogroup" aria-label={t('assignment.chooseInspector')} className="flex flex-col gap-1.5">
        {list.map((inspector) => (
          <label key={inspector.id} className="flex cursor-pointer items-center gap-2.5 text-body text-ink">
            <input
              type="radio"
              value={inspector.id}
              checked={chosen?.id === inspector.id}
              onChange={() => setChosen(inspector)}
              className="accent-primary"
            />
            {fullName(inspector)}
            {proposed?.id === inspector.id && <Pill tone="teal">{t('assignment.proposed').replace(':', '')}</Pill>}
          </label>
        ))}
      </div>
      <div className="flex gap-2">
        <Button size="sm" disabled={!chosen || busy} onClick={() => onPick(chosen)}>
          {busy ? t('assignment.assigning') : confirmLabel}
        </Button>
        <Button size="sm" variant="secondary" onClick={onCancel} data-testid="anulo-zgjedhjen">
          {t('common.cancel')}
        </Button>
      </div>
    </div>
  )
}

/** The "Anulim i kërkuar" badge + who asked, when and why. */
export function RequestBadge({ request }) {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col items-start gap-1" data-testid="anulim-kerkuar">
      <Pill tone="amber">{t('cancellation.requested')}</Pill>
      <span className="text-caption text-ink-2">
        {t('cancellation.requestedBy', { name: fullName(request.nga), date: dateTime(request.at), reason: request.arsyeja })}
      </span>
    </div>
  )
}

export default function CaseActions({ rast, role, userId, available = [], onChanged }) {
  const { t } = useTranslation()
  const [mode, setMode] = useState(null) // null | 'reassign' | 'cancel' | 'request' | 'refuse'
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [ask, confirmDialog] = useConfirm()
  const pending = rast.anulim_kerkuar

  async function run(call, message) {
    setError('')
    setBusy(true)
    try {
      await call()
      setMode(null)
      onChanged(message)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const reassign = (inspector) =>
    run(() => api.post(`/kerkesa/${rast.id}/cakto`, { inspektori_id: inspector.id }),
      t('assignment.reassigned', { numri: rast.numri_gjurmimit, name: fullName(inspector) }))
  const cancel = (arsyeja) =>
    run(() => api.post(`/kerkesa/${rast.id}/anulo`, { arsyeja: arsyeja || null }),
      t('cancellation.cancelled', { numri: rast.numri_gjurmimit }))
  const request = (arsyeja) =>
    run(() => api.post(`/kerkesa/${rast.id}/kerko-anulim`, { arsyeja }), t('cancellation.requestSent'))
  // STEP 27: approving the inspector's request cancels the case for good, so ask first.
  async function approve() {
    const ok = await ask({
      title: t('cancellation.confirmTitle', { numri: rast.numri_gjurmimit }),
      text: t('cancellation.confirmText'),
      confirmLabel: t('cancellation.confirm'),
      tone: 'danger',
    })
    if (ok) await cancel('')
  }
  const refuse = (arsyeja) =>
    run(() => api.post(`/kerkesa/${rast.id}/refuzo-anulim`, { arsyeja: arsyeja || null }), t('cancellation.refused'))

  if (rast.status !== 'caktuar') return null
  const isDirector = role === 'drejtor'
  const isOwnInspector = role === 'inspektor' && rast.inspektori?.id === userId

  return (
    <div className="flex flex-col gap-2.5" data-testid="veprimet-rastit">
      {confirmDialog}
      {error && !mode && <Alert>{error}</Alert>}
      {pending && <RequestBadge request={pending} />}
      <div className="flex flex-wrap gap-2">
        {isDirector && pending && (
          <>
            <Button size="sm" variant="destructive" disabled={busy} onClick={approve}>
              {t('cancellation.confirm')}
            </Button>
            <Button size="sm" variant="secondary" disabled={busy} onClick={() => setMode('refuse')}>
              {t('cancellation.refuse')}
            </Button>
          </>
        )}
        {isDirector && (
          <>
            <Button size="sm" variant="secondary" disabled={busy || available.length === 0} onClick={() => setMode(mode === 'reassign' ? null : 'reassign')}>
              {t('assignment.reassign')}
            </Button>
            {!pending && (
              <Button size="sm" variant="destructive" disabled={busy} onClick={() => setMode('cancel')}>
                {t('cancellation.cancel')}
              </Button>
            )}
          </>
        )}
        {isOwnInspector && !pending && (
          <Button size="sm" variant="destructive" disabled={busy} onClick={() => setMode('request')}>
            {t('cancellation.request')}
          </Button>
        )}
      </div>

      {mode === 'reassign' && (
        <InspectorPicker
          options={available}
          exclude={rast.inspektori?.id}
          busy={busy}
          confirmLabel={t('assignment.reassign')}
          onPick={reassign}
          onCancel={() => setMode(null)}
        />
      )}
      {mode === 'cancel' && (
        <ReasonDialog
          title={t('cancellation.cancelTitle', { numri: rast.numri_gjurmimit })}
          label={t('cancellation.reason')}
          confirmLabel={t('cancellation.cancel')}
          busy={busy}
          error={error}
          onConfirm={cancel}
          onClose={() => setMode(null)}
        />
      )}
      {mode === 'request' && (
        <ReasonDialog
          title={t('cancellation.requestTitle', { numri: rast.numri_gjurmimit })}
          label={t('cancellation.reason')}
          confirmLabel={t('cancellation.send')}
          busy={busy}
          error={error}
          onConfirm={request}
          onClose={() => setMode(null)}
        />
      )}
      {mode === 'refuse' && (
        <ReasonDialog
          title={t('cancellation.refuseTitle')}
          label={t('cancellation.note')}
          required={false}
          confirmLabel={t('cancellation.refuse')}
          busy={busy}
          error={error}
          onConfirm={refuse}
          onClose={() => setMode(null)}
        />
      )}
    </div>
  )
}

/** Table of cancelled cases (director page, admin dashboard). */
export function CancelledTable({ rows }) {
  const { t } = useTranslation()
  if (rows.length === 0) return <EmptyState title={t('cancelled.empty')} hint={t('cancelled.emptyHint')} />
  return (
    <TableFrame label={t('cancelled.title')}>
      <table className={`${TABLE.table} min-w-[760px]`} data-testid="te-anuluarat">
        <thead className={TABLE.head}>
          <tr className={TABLE.headRow}>
            <th className={TABLE.th}>{t('cancellation.case')}</th>
            <th className={TABLE.th}>{t('cancellation.inspector')}</th>
            <th className={TABLE.th}>{t('cancellation.reason')}</th>
            <th className={TABLE.th}>{t('cancelled.by')}</th>
            <th className={TABLE.th}>{t('cancelled.when')}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} className="align-top" data-id={r.id}>
              <td className={`${TABLE.td} text-body font-semibold text-ink`}>{r.numri_gjurmimit}</td>
              <td className={`${TABLE.td} text-meta text-ink-2`}>{r.inspektori ? fullName(r.inspektori) : '—'}</td>
              <td className={`${TABLE.td} wrap text-meta text-ink`}>{r.anulimi?.arsyeja}</td>
              <td className={`${TABLE.td} text-meta text-ink-2`}>{r.anulimi?.nga ? fullName(r.anulimi.nga) : '—'}</td>
              <td className={`${TABLE.td} date text-meta text-ink-2`}>{dateTime(r.anulimi?.at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableFrame>
  )
}
