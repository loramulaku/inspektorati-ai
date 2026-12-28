import { describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import { auditDetails, auditParams, auditValues, matchUsers, pageCount, userFieldError } from './helpers'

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

describe('auditDetails (STEP 27)', () => {
  const t = i18n.getFixedT('sq')

  it('shows field names and code values in words, never the raw code', () => {
    const details = auditDetails(t, { status: 'per_caktim', urgjenca: 'e_larte', override: true, data_fillimit: '2026-11-03' })
    expect(details).toEqual([
      { key: 'status', label: 'Statusi', text: 'Për caktim' },
      { key: 'urgjenca', label: 'Urgjenca', text: 'E lartë' },
      { key: 'override', label: 'Ndryshuar nga drejtori', text: 'Po' },
      { key: 'data_fillimit', label: 'Data e fillimit', text: '2026-11-03' },
    ])
  })

  it('tells a procesverbal status from a request status, and lists arrays as text', () => {
    expect(auditDetails(t, { status: 'perfunduar' })[0].text).toBe('I përfunduar')
    expect(auditDetails(t, { fushat: ['bazat', 'me_miratim'] })[0].text).toBe('Bazat ligjore, Me miratim')
    expect(auditDetails(t, { rezultatet: [{ nr: 1, neni: 'Neni 33' }, { nr: 2, neni: 'Neni 40' }] })[0].text).toBe('Neni 33, Neni 40')
    expect(auditDetails(t, { nenet: [] })[0].text).toBe('—')
  })

  it('spells out an unknown field instead of showing the code, and is empty when nothing was recorded', () => {
    expect(auditDetails(t, { fusha_e_re: 'x' })[0].label).toBe('Fusha e re')
    expect(auditDetails(t, null)).toEqual([])
    // STEP 36: a report's kind is not a leave type; its status and a decision's have their own labels
    expect(auditDetails(t, { lloji: 'vjetor' }, 'raport')[0].text).toBe('Raporti vjetor')
    expect(auditDetails(t, { lloji: 'gjashtemujor', status: 'kthyer' }, 'raport').map((d) => d.text))
      .toEqual(['Raporti gjashtëmujor', 'Kthyer për korrigjim'])
    expect(auditDetails(t, { statusi: 'leshuar' }, 'vendim_gjobe')[0].text).toBe('Lëshuar')
    expect(auditDetails(t, { lloji: 'vjetor' }, 'pushim')[0].text).toBe('Pushim vjetor')
  })

  it('has a label for every audit action the backend records, in every language', () => {
    const actions = ['ai_kategorizim', 'ai_kategorizim_deshtoi', 'kategorizim_konfirmuar', 'kategorizim_korrigjuar',
      'kategorizim_manual', 'rag_nenet', 'caktim_propozuar', 'caktim_ndryshuar', 'rikaktim', 'caktim_hequr', 'pushim_caktuar',
      'pushim_kthim', 'anulim', 'anulim_kerkese', 'anulim_refuzuar', 'inspektor_shtuar', 'inspektor_hequr',
      'procesverbal_krijuar', 'procesverbal_ruajtur', 'procesverbal_perfunduar', 'procesverbal_rihapur',
      'lloji_konfirmuar', 'lloji_korrigjuar', 'lloji_manual', 'nenet_konfirmuar', 'nenet_hequr', 'evidenca_ndryshuar',
      // STEP 31: a complaint waiting for the Gemini budget; the team chat
      'ai_kategorizim_ne_pritje', 'biseda_ndryshuar', 'biseda_fshire', 'biseda_ngulur', 'biseda_ngulja_hequr']
    for (const language of ['sq', 'en', 'sr']) {
      for (const action of actions) {
        expect(i18n.exists(`auditActions.${action}`, { lng: language }), `${language}: ${action}`).toBe(true)
      }
    }
  })
})

describe('users page helpers (STEP 27)', () => {
  const users = [
    { emri: 'Agim', mbiemri: 'Berisha', email: 'agim@vushtrri.test' },
    { emri: 'Drita', mbiemri: 'Gashi', email: 'drita@vushtrri.test' },
  ]

  it('finds users by name or email, case ignored', () => {
    expect(matchUsers(users, '')).toHaveLength(2)
    expect(matchUsers(users, 'gashi').map((u) => u.emri)).toEqual(['Drita'])
    expect(matchUsers(users, 'AGIM@').map((u) => u.emri)).toEqual(['Agim'])
    expect(matchUsers(users, 'zzz')).toEqual([])
  })

  it('checks a field when it is left', () => {
    expect(userFieldError('emri', '')).toBe('validation.required')
    expect(userFieldError('emri', 'A')).toBe('validation.name')
    expect(userFieldError('emri', 'Ana')).toBe('')
    expect(userFieldError('email', 'jo-email')).toBe('validation.email')
    expect(userFieldError('email', 'ana@vushtrri.test')).toBe('')
    expect(userFieldError('password', 'short')).toBe('admin.passwordHint')
    expect(userFieldError('password', 'longenough')).toBe('')
    expect(userFieldError('telefoni', '')).toBe('')
  })
})
