import { afterEach, describe, expect, it } from 'vitest'
import i18n, { DEFAULT_LANGUAGE, LANGUAGES, STORAGE_KEY, savedLanguage } from './i18n'
import { SUBCATEGORY_KEYS, messageText, subcategoryLabel } from './labels'
import en from './locales/en.json'
import sq from './locales/sq.json'
import sr from './locales/sr.json'

const FILES = { sq, en, sr }
// i18next plural forms (Serbian also has "few"): compared by their base key
const PLURAL = /_(zero|one|two|few|many|other)$/

function keys(object, prefix = '') {
  return Object.entries(object).flatMap(([key, value]) => {
    const path = prefix ? `${prefix}.${key}` : key
    if (Array.isArray(value)) return [`${path}[${value.length}]`]
    return value && typeof value === 'object' ? keys(value, path) : [path]
  })
}

const baseKeys = (file) => [...new Set(keys(file).map((k) => k.replace(PLURAL, '')))].sort()

describe('locale files', () => {
  it('have exactly the same keys in sq, en and sr', () => {
    const reference = baseKeys(sq)
    expect(baseKeys(en)).toEqual(reference)
    expect(baseKeys(sr)).toEqual(reference)
  })

  it('no longer mention the removed "Nenet përkatëse" panel (STEP 28)', () => {
    for (const file of [sq, en, sr]) expect(JSON.stringify(file)).not.toMatch(/Nenet përkatëse|Relevant articles|Relevantni članovi/i)
  })

  it('have no empty translations', () => {
    for (const [language, file] of Object.entries(FILES)) {
      const t = i18n.getFixedT(language)
      for (const key of keys(file)) {
        // arrays are listed as "path[length]"
        expect(t(key.replace(/\[\d+\]$/, ''), { returnObjects: true }), `${language}: ${key}`).toBeTruthy()
      }
    }
  })

  it('have every plural form each language needs', () => {
    for (const base of ['assignment.subtitle', 'categorization.filesCount']) {
      const [section, name] = base.split('.')
      expect(sq[section][`${name}_one`]).toBeTruthy()
      expect(en[section][`${name}_other`]).toBeTruthy()
      expect(sr[section][`${name}_few`]).toBeTruthy()
    }
  })

  it('translate every fixed label set', () => {
    for (const file of Object.values(FILES)) {
      for (const key of Object.values(SUBCATEGORY_KEYS)) expect(file.subcategories[key]).toBeTruthy()
      for (const role of ['inspektor', 'drejtor', 'admin']) expect(file.roles[role]).toBeTruthy()
      for (const level of ['e_ulet', 'mesme', 'e_larte']) expect(file.urgency[level]).toBeTruthy()
      for (const status of ['e_re', 'per_caktim', 'caktuar', 'mbyllur']) expect(file.status[status]).toBeTruthy()
      expect(file.dates.weekdays).toHaveLength(7)
      expect(file.dates.months).toHaveLength(12)
      expect(file.tracking.steps).toHaveLength(5)
    }
  })
})

describe('language choice', () => {
  afterEach(async () => {
    await i18n.changeLanguage(DEFAULT_LANGUAGE)
    globalThis.localStorage?.clear?.()
  })

  it('defaults to Albanian', () => {
    expect(DEFAULT_LANGUAGE).toBe('sq')
    expect(LANGUAGES.map((l) => l.code)).toEqual(['sq', 'en', 'sr'])
  })

  it('switches the texts and remembers the choice', async () => {
    const store = {}
    globalThis.localStorage = {
      getItem: (k) => store[k] ?? null,
      setItem: (k, v) => {
        store[k] = String(v)
      },
      clear: () => Object.keys(store).forEach((k) => delete store[k]),
    }
    expect(i18n.t('nav.inspectors')).toBe('Inspektorët')
    await i18n.changeLanguage('en')
    expect(i18n.t('nav.inspectors')).toBe('Inspectors')
    expect(store[STORAGE_KEY]).toBe('en')
    expect(savedLanguage()).toBe('en')
    await i18n.changeLanguage('sr')
    expect(i18n.t('nav.inspectors')).toBe('Inspektori')
    expect(savedLanguage()).toBe('sr')
  })

  it('ignores an unknown saved language', () => {
    globalThis.localStorage = { getItem: () => 'de', setItem: () => {} }
    expect(savedLanguage()).toBe('sq')
  })
})

describe('labels', () => {
  it('translate subcategories and leave unknown names as they are', async () => {
    const t = i18n.getFixedT('en')
    expect(subcategoryLabel(t, 'Ndriçim publik')).toBe('Street lighting')
    expect(subcategoryLabel(t, 'Diçka tjetër')).toBe('Diçka tjetër')
    expect(subcategoryLabel(t, null)).toBe('')
  })

  it('show validation messages with their parameters', () => {
    const t = i18n.getFixedT('sq')
    expect(messageText(t, 'validation.required')).toBe('Kjo fushë është e detyrueshme')
    expect(messageText(t, { key: 'validation.tooLong', limit: 255 })).toBe('Teksti është shumë i gjatë (maksimumi 255 karaktere)')
    expect(messageText(t, '')).toBe('')
  })
})
