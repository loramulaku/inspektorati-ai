import { describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import { auditParams, auditValues, pageCount } from './helpers'

describe('auditParams', () => {
  it('sends only the filters that are set', () => {
    expect(auditParams({ entiteti: '', veprimi: 'anulim', perdoruesi_id: '', nga: '2026-11-01', deri: '' }, 2)).toEqual({
      page: 2,
      per_page: 25,
      veprimi: 'anulim',
      nga: '2026-11-01',
    })
  })
})

describe('pageCount', () => {
  it('rounds up and never goes below one page', () => {
    expect(pageCount(51, 25)).toBe(3)
    expect(pageCount(50, 25)).toBe(2)
    expect(pageCount(0, 25)).toBe(1)
  })
})

describe('auditValues', () => {
  it('writes a recorded value as short text', () => {
    expect(auditValues({ inspektori_id: 3, override: true })).toBe('inspektori_id: 3 · override: true')
    expect(auditValues({ rezultatet: [{ nr: 1 }] })).toBe('rezultatet: [{"nr":1}]')
    expect(auditValues(null)).toBe('—')
    expect(auditValues({})).toBe('—')
  })
})

describe('step 18 labels', () => {
  it('translate the cancelled status, audit actions and new notifications in every language', () => {
    for (const language of ['sq', 'en', 'sr']) {
      const t = i18n.getFixedT(language)
      for (const key of ['status.anuluar', 'publicStatus.anuluar', 'auditActions.rikaktim', 'auditActions.anulim',
        'auditActions.anulim_kerkese', 'auditActions.anulim_refuzuar', 'notifications.kerkesa_anuluar',
        'notifications.anulim_refuzuar', 'errors.user_has_history', 'errors.category_protected']) {
        expect(i18n.exists(key, { lng: language }), `${language}: ${key}`).toBe(true)
        expect(t(key)).not.toBe(key)
      }
    }
    expect(i18n.getFixedT('en')('status.anuluar')).toBe('Cancelled')
    expect(i18n.getFixedT('sr')('publicStatus.anuluar')).toBe('Zatvoreno')
  })
})
