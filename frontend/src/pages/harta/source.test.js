import { afterAll, describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import { LOCATION_SOURCES, canCorrect, locationSource } from './format'

/* STEP 33: where a case's point came from, in words, and who may correct it. */

const t = i18n.getFixedT('sq')

describe('locationSource', () => {
  it('names every source with its precision', () => {
    expect(LOCATION_SOURCES.map((burimi) => locationSource(t, { burimi, perafert: false }))).toEqual([
      'nga qytetari · E saktë',
      'gjetur nga AI · E saktë',
      'mësuar nga korrigjimet · E saktë',
      'e vendosur nga drejtori · E saktë',
      'e vendosur nga inspektori · E saktë',
      'gjetur nga teksti · E saktë',
    ])
    expect(locationSource(t, { burimi: 'ai', perafert: true })).toBe('gjetur nga AI · Vendndodhje e përafërt')
    expect(locationSource(t, { burimi: 'tekst', perafert: true })).toBe('gjetur nga teksti · Vendndodhje e përafërt')
  })

  it('says so when the source is unknown', () => {
    expect(locationSource(t, { burimi: null, perafert: false })).toBe('burim i panjohur · E saktë')
    expect(locationSource(t, { burimi: 'diku', perafert: true })).toBe('burim i panjohur · Vendndodhje e përafërt')
  })

  it('is translated in English and Serbian', () => {
    for (const lang of ['en', 'sr']) {
      const other = i18n.getFixedT(lang)
      for (const burimi of LOCATION_SOURCES) {
        const text = locationSource(other, { burimi, perafert: true })
        expect(text).not.toContain('map.source')
        expect(text).not.toBe(locationSource(t, { burimi, perafert: true }))
      }
    }
  })
})

describe('canCorrect', () => {
  const item = { inspektori_id: 7 }
  it('lets the director and the case\'s primary inspector correct the point', () => {
    expect(canCorrect({ role: 'drejtor', id: 1 }, item)).toBe(true)
    expect(canCorrect({ role: 'inspektor', id: 7 }, item)).toBe(true)
  })
  it('does not let another inspector, the admin or nobody correct it', () => {
    expect(canCorrect({ role: 'inspektor', id: 8 }, item)).toBe(false)
    expect(canCorrect({ role: 'inspektor', id: 8 }, { inspektori_id: null })).toBe(false)
    expect(canCorrect({ role: 'admin', id: 7 }, item)).toBe(false)
    expect(canCorrect(null, item)).toBe(false)
  })
})

afterAll(() => i18n.changeLanguage('sq'))
