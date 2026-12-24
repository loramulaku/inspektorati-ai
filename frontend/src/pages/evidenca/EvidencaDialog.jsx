import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, errorMessage } from '../../api/client'
import { Alert, Button, Field, Input, Select, Textarea } from '../../components/ui'
import { OPEN, RESULTS, canExtend, formFromRow, patchFromForm, shortDate } from './helpers'

/* Editing one register row: protocol number, type + deadline days, start date, the
   one-time extension (LPPA Art. 99) and the decision (result, end date, reference,
   deciding officer). Only the changed fields are sent. */

export default function EvidencaDialog({ row, types, officers, onSaved, onClose }) {
  const { t } = useTranslation()
  const [form, setForm] = useState(() => formFromRow(row))
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const set = (field) => (event) => setForm((current) => ({ ...current, [field]: event.target.value }))
  const extendable = canExtend(row)
  // the active types, plus the case's own type if it was deactivated since
  const choices = types.filter((type) => type.aktiv || String(type.id) === form.lloji_parashtreses_id)

  function pickType(event) {
    const id = event.target.value
    const type = types.find((item) => String(item.id) === id)
    setForm((current) => ({ ...current, lloji_parashtreses_id: id, afati_dite: type ? String(type.afati_dite) : current.afati_dite }))
  }

  async function submit(event) {
    event.preventDefault()
    setError('')
    const patch = patchFromForm(form, row)
    if (Object.keys(patch).length === 0) {
      setError(t('register.dialog.nothing'))
      return
    }
    setSaving(true)
    try {
      await api.patch(`/evidenca/${row.burimi}/${row.id}`, patch)
      onSaved(t('register.dialog.saved'))
    } catch (err) {
      setError(errorMessage(err))
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 z-30 flex items-start justify-center overflow-y-auto bg-ink/40 px-4 py-8" onMouseDown={onClose}>
      <form
        role="dialog"
        aria-modal="true"
        aria-label={t('register.dialog.title', { numri: row.numri_gjurmimit })}
        data-testid="evidenca-dialog"
        onMouseDown={(event) => event.stopPropagation()}
        onSubmit={submit}
        noValidate
        className="flex w-full max-w-[620px] flex-col gap-4 rounded-card border border-line bg-surface px-5 py-[18px] shadow-xl"
      >
        <div>
          <h2 className="text-card-title font-bold text-ink">{t('register.dialog.title', { numri: row.numri_gjurmimit })}</h2>
          <p className="text-meta text-ink-2">
            {row.parashtruesi}
            {row.burimi === 'ankese' && ` · ${t('register.appeal')}`}
          </p>
        </div>
        {error && <Alert>{error}</Alert>}

        <fieldset className="flex flex-col gap-3">
          <legend className="mb-1 text-meta font-bold text-ink">{t('register.dialog.caseSection')}</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t('register.columns.protocol')} htmlFor="e-protokolli" optional>
              <Input id="e-protokolli" value={form.numri_protokollit} onChange={set('numri_protokollit')} maxLength={40} placeholder="13/31551/26" />
            </Field>
            <Field label={t('register.dialog.start')} htmlFor="e-fillimi">
              <Input id="e-fillimi" type="date" value={form.data_fillimit} onChange={set('data_fillimit')} />
            </Field>
            <Field label={t('register.columns.type')} htmlFor="e-lloji">
              <Select id="e-lloji" value={form.lloji_parashtreses_id} onChange={pickType}>
                {!form.lloji_parashtreses_id && <option value="">—</option>}
                {choices.map((type) => (
                  <option key={type.id} value={type.id}>
                    {type.emri}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label={t('register.columns.deadline')} htmlFor="e-afati" hint={t('register.dialog.deadlineInfo', { date: shortDate(row.afati_efektiv) })}>
              <Input id="e-afati" type="number" min={1} max={365} value={form.afati_dite} onChange={set('afati_dite')} />
            </Field>
          </div>
        </fieldset>

        <fieldset className="flex flex-col gap-3">
          <legend className="mb-1 text-meta font-bold text-ink">{t('register.dialog.extension')}</legend>
          {row.afat_shtyrje_data ? (
            <p className="text-meta text-ink" data-testid="extension-done">
              {t('register.dialog.extensionDone', { date: shortDate(row.afat_shtyrje_data), reason: row.afat_shtyrje_arsye })}
            </p>
          ) : extendable ? (
            <div className="grid gap-3 sm:grid-cols-[180px_minmax(0,1fr)]">
              <Field label={t('register.dialog.extensionDate')} htmlFor="e-shtyrja">
                <Input id="e-shtyrja" type="date" value={form.afat_shtyrje_data} onChange={set('afat_shtyrje_data')} min={row.afati_fillestar} />
              </Field>
              <Field label={t('register.dialog.extensionReason')} htmlFor="e-arsyeja" hint={t('register.dialog.extensionHint')}>
                <Textarea id="e-arsyeja" value={form.afat_shtyrje_arsye} onChange={set('afat_shtyrje_arsye')} className="!h-[64px]" maxLength={2000} />
              </Field>
            </div>
          ) : (
            <p className="text-meta text-ink-2">{t('register.dialog.extensionClosed')}</p>
          )}
        </fieldset>

        <fieldset className="flex flex-col gap-3">
          <legend className="mb-1 text-meta font-bold text-ink">{t('register.dialog.decision')}</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t('register.columns.result')} htmlFor="e-rezultati">
              <Select id="e-rezultati" value={form.rezultati} onChange={set('rezultati')}>
                {RESULTS.map((result) => (
                  <option key={result} value={result}>
                    {t(`results.${result}`)}
                  </option>
                ))}
              </Select>
            </Field>
            {form.rezultati !== OPEN && (
              <Field label={t('register.columns.endDate')} htmlFor="e-perfundimi" required>
                <Input id="e-perfundimi" type="date" value={form.data_perfundimit} onChange={set('data_perfundimit')} />
              </Field>
            )}
            <Field label={t('register.columns.reference')} htmlFor="e-referenca" optional>
              <Input id="e-referenca" value={form.numri_references_dokumentit} onChange={set('numri_references_dokumentit')} maxLength={60} />
            </Field>
            {form.rezultati !== OPEN && (
              <Field label={t('register.columns.officer')} htmlFor="e-zyrtari">
                <Select id="e-zyrtari" value={form.zyrtari_vendosi_id} onChange={set('zyrtari_vendosi_id')}>
                  <option value="">{t('register.dialog.selectOfficer')}</option>
                  {officers.map((officer) => (
                    <option key={officer.id} value={officer.id}>
                      {officer.emri} {officer.mbiemri}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
          </div>
        </fieldset>

        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" disabled={saving}>
            {saving ? t('common.saving') : t('register.dialog.save')}
          </Button>
        </div>
      </form>
    </div>
  )
}
