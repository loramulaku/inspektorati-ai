import { describe, expect, it } from 'vitest'
import en from './en.json'
import sq from './sq.json'
import sr from './sr.json'

/* STEP 44: no " — " dash in the UI texts: each sentence reads with a colon, a period or a comma instead. */

function texts(node, path = '') {
  return Object.entries(node).flatMap(([key, value]) =>
    typeof value === 'string' ? [[`${path}${key}`, value]] : texts(value, `${path}${key}.`),
  )
}

describe('the UI texts', () => {
  it.each([['sq', sq], ['en', en], ['sr', sr]])('%s has no em dash', (_, locale) => {
    expect(texts(locale).filter(([, value]) => value.includes('—'))).toEqual([])
  })

  it('reads naturally where the dash was', () => {
    expect(sq.landing.lead).toBe(
      'Paraqitni kërkesë ose ankesë pa llogari, ndiqni statusin me numrin e gjurmimit. Inspektorët veprojnë me ndihmën e AI-së.',
    )
    expect(sq.fineDecision.scenarios.A).toBe('A: Person fizik, konstatim në terren')
    expect(sq.admin.noSector).toBe('Pa sektor')
  })
})
