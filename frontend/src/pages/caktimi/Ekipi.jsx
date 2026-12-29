import { Users, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { Alert, Button, IconButton, Modal, Pill, useConfirm } from '../../components/ui'
import { InspectorPicker } from './CaseActions'
import { fullName } from './helpers'

/* The team of an assigned case (director): the primary inspector first, then the
   extra ones. "+ Shto inspektor" adds an available inspector (STEP 42: in a dialog that can be dropped); × removes
   an extra one (the primary is changed with "Ricakto"). */

export default function Ekipi({ rast, editable, onChanged }) {
  const { t } = useTranslation()
  const [free, setFree] = useState(null) // null = picker closed
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [ask, confirmDialog] = useConfirm()
  const team = rast.ekipi?.length ? rast.ekipi : rast.inspektori ? [{ ...rast.inspektori, kryesor: true }] : []

  async function run(call, message) {
    setError('')
    setBusy(true)
    try {
      await call()
      setFree(null)
      onChanged(message)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  // closing the picker drops the choice and any message: the team is exactly as it was
  function close() {
    setFree(null)
    setError('')
  }

  async function openPicker() {
    setError('')
    try {
      const { data } = await api.get(`/kerkesa/${rast.id}/ekipi`)
      setFree(data.te_lire)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const add = (inspector) =>
    run(() => api.post(`/kerkesa/${rast.id}/ekipi`, { inspektori_id: inspector.id }),
      t('team.added', { name: fullName(inspector), numri: rast.numri_gjurmimit }))
  // STEP 27: removing a member is asked first (the × is easy to hit by mistake).
  async function remove(member) {
    const ok = await ask({
      title: t('team.removeTitle', { name: fullName(member) }),
      text: t('team.removeText', { numri: rast.numri_gjurmimit }),
      confirmLabel: t('team.removeConfirm'),
      tone: 'danger',
    })
    if (ok) await removeNow(member)
  }
  const removeNow = (member) =>
    run(() => api.delete(`/kerkesa/${rast.id}/ekipi/${member.id}`),
      t('team.removed', { name: fullName(member), numri: rast.numri_gjurmimit }))

  return (
    <div className="flex flex-col gap-2" data-testid="ekipi">
      {confirmDialog}
      {error && free === null && <Alert>{error}</Alert>}
      <div className="flex flex-wrap items-center gap-2">
        <span className="flex items-center gap-1.5 text-meta font-semibold text-ink-2">
          <Users size={15} className="text-primary" aria-hidden="true" />
          {t('team.title')}
        </span>
        {team.map((member) => (
          <span
            key={member.id}
            className="inline-flex items-center gap-1.5 rounded-pill border border-line bg-surface py-1 pr-1.5 pl-3 text-meta font-semibold text-ink"
            data-id={member.id}
            data-kryesor={member.kryesor}
          >
            {fullName(member)}
            {member.kryesor && <Pill tone="teal">{t('team.primary')}</Pill>}
            {editable && !member.kryesor && (
              <IconButton
                onClick={() => remove(member)}
                disabled={busy}
                label={t('team.removeLabel', { name: fullName(member) })}
                className="!rounded-full !p-0.5 hover:!bg-danger-bg hover:!text-danger"
                data-testid="hiq-nga-ekipi"
              >
                <X size={13} />
              </IconButton>
            )}
          </span>
        ))}
        {/* kept while its dialog is open, so the focus can come back to it when the dialog closes */}
        {editable && (
          <Button size="sm" variant="soft" onClick={openPicker} disabled={busy} aria-haspopup="dialog" aria-expanded={free !== null} data-testid="shto-ne-ekip">
            {t('team.add')}
          </Button>
        )}
      </div>
      {/* STEP 42: a dialog — "Anulo", Esc or a click outside closes it and nothing is saved or changed */}
      {editable && free !== null && (
        <Modal
          title={t('team.addTitle', { numri: rast.numri_gjurmimit })}
          description={free.length ? t('team.addHint') : undefined}
          onClose={close}
          testid="shto-ne-ekip-dialog"
        >
          {error && <Alert>{error}</Alert>}
          {free.length === 0 ? (
            <div className="flex flex-col gap-3">
              <span className="text-meta text-ink-2">{t('team.noneFree')}</span>
              <div className="flex justify-end">
                <Button size="sm" variant="secondary" onClick={close} data-testid="anulo-shtimin">
                  {t('common.cancel')}
                </Button>
              </div>
            </div>
          ) : (
            <InspectorPicker options={free} busy={busy} confirmLabel={t('team.addConfirm')} onPick={add} onCancel={close} />
          )}
        </Modal>
      )}
    </div>
  )
}
