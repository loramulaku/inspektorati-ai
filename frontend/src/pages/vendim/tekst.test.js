import { describe, expect, it } from 'vitest'
import { amountAllowed, blockText, buildDocument, copiesNote, docDate, mask, missingFields, numberWords, paginate, partyRuns, streetName } from './tekst'

const TEMPLATE = {
  prefiksi: '13',
  llogaria: '1000650310000041',
  dite_pagese: 15,
  dite_ankese: 8,
  baza_ligjore: 'Bazuar në nenet 44 dhe 83 të Ligjit … Inspektorati Komunal nxjerr këtë:',
  keshilla_juridike: 'Kundër këtij vendimi, pala e pakënaqur mund të ushtrojë ankesë brenda {dite_ankese} ditëve pranë Komisionit.',
  verejtja: 'Nëse gjoba paguhet në afat prej {dite_pagese} ditësh nga dita e shqiptimit, paguan vetëm 50%.',
  shperndarja: ['1x1 Palës', '1x1 Arkivës'],
}

const A = {
  skenari: 'A',
  pala: { emri: 'Besnik', mbiemri: 'Hoxha', nr_personal: '1006543229', vendbanimi: 'Vushtrri', rruga: 'Dëshmorët' },
  automjeti: {},
  nr_katalogut: 241,
  neni_ndeshkues: '168',
  shuma: 150,
  data_vendimit: '2026-12-22',
  numri_shfaqur: '13 Nr.45',
  nr_fatures: '1201',
  arsyetimi: ['Paragrafi i parë.', 'Paragrafi i dytë.'],
  foto_bashkangjitur: true,
  nr_karteles_nenshkrimi: 'KVU 0019',
}

describe('the amount in Albanian words (the same examples as the server)', () => {
  it.each([
    [100, 'njëqind'], [150, 'njëqind e pesëdhjetë'], [200, 'dyqind'], [250, 'dyqind e pesëdhjetë'], [500, 'pesëqind'],
    [1000, 'një mijë'], [1250, 'një mijë e dyqind e pesëdhjetë'], [75, 'shtatëdhjetë e pesë'], [15, 'pesëmbëdhjetë'],
    [2000, 'dy mijë'],
  ])('%i → %s', (amount, words) => expect(numberWords(amount)).toBe(words))
  it('nothing for a non-integer', () => expect(numberWords('abc')).toBe(''))
})

describe('the rules shared with the server', () => {
  it('masks personal numbers and VIN', () => {
    expect(mask('1006543229')).toBe('10065****29')
    expect(mask('WVWZZZ1JZXW000001')).toBe('WVWZZ****01')
    expect(mask('')).toBe('')
  })
  it('keeps the amount inside the range', () => {
    expect(amountAllowed('150', [[100, 500]])).toBe(true)
    expect(amountAllowed('600', [[100, 500]])).toBe(false)
    expect(amountAllowed('75', [[50, 50], [100, 100]])).toBe(false)
    expect(amountAllowed('300', [])).toBe(true)
    expect(amountAllowed('1.5', [])).toBe(false)
  })
  it('lists the required fields of each scenario', () => {
    expect(missingFields(A)).toEqual([])
    expect(missingFields({ ...A, skenari: 'B' })).toEqual(['pala.biznesi', 'pala.forma', 'pala.nrb', 'pala.adresa_selise',
      'automjeti.lloji', 'automjeti.marka', 'automjeti.ngjyra', 'automjeti.vin', 'automjeti.targat'])
    expect(missingFields({ ...A, skenari: 'D', pala: {} })).toEqual(['pala.forma', 'pala.biznesi', 'pala.nrb', 'pala.rruga',
      'pala.seli', 'pala.pergjegjesi', 'pala.nr_personal', 'pala.urdhresa', 'd_veprimi', 'd_pershkrimi', 'pv_meparshem_nr',
      'pv_meparshem_data'])
    expect(missingFields({ ...A, shuma: '', arsyetimi: [' '] })).toEqual(['shuma', 'arsyetimi'])
  })
  it('formats the dates', () => {
    expect(docDate('2026-12-22')).toBe('22.12.2026')
    expect(docDate('2026-12-22', '/')).toBe('22/12/2026')
  })
})

describe('the document (always Albanian, the exact order)', () => {
  const texts = (blocks) => blocks.map(blockText)

  it('has every fixed text of scenario A in the official order', () => {
    const blocks = buildDocument(A, TEMPLATE)
    expect(blocks.map((b) => b.id)).toEqual(['emblemat', 'koka', 'drejtoria', 'inspektorati', 'numri', 'baza', 'titulli',
      'nentitulli', 'pika-pala', 'pika-gjoba', 'pika-fuqia', 'arsyetim', 'arsyetimi-0', 'arsyetimi-1', 'andaj', 'fletepagesa',
      'foto', 'keshilla', 'nenshkrimi', 'verejtje'])
    const all = texts(blocks)
    expect(all[1]).toBe('Republika e Kosovës Komuna Vushtrri')
    expect(all[4]).toBe('13 Nr.45\n22/12/2026')
    expect(all[6]).toBe('V E N D I M')
    expect(all[7]).toBe('Për ndëshkim me gjobë')
    expect(all[8]).toBe('Kundër Besnik Hoxha, me nr. të letërnjoftimit 1006543229 të Republikës së Kosovës, me banim në ' +
      'Vushtrri, komuna Vushtrri, në rrugën "Dëshmorët", sepse ekziston dyshimi i bazuar se i njëjti ka kryer ' +
      'kundërvajtje bazuar në Rregulloren për Shërbimet Publike Komunale Nr. 155/13, datë 27.06.2013.')
    expect(all[9]).toBe('Shqiptohet gjoba në shumë prej 150 € (njëqind e pesëdhjetë euro), të cilën gjobë është i obliguar ' +
      'ta paguajë në afat prej 15 ditësh në llogarinë rrjedhëse të komunës 1000650310000041, konform Rregullores së ' +
      'lartcekur.\nTë bashkangjitur keni Faturën Nr 1201')
    expect(all[10]).toBe('Vendimi hyn në fuqi ditën e nënshkrimit.')
    expect(all[11]).toBe('A r s y e t i m')
    expect(all[14]).toBe('Andaj, nga e gjithë kjo që u cek më lartë, u vendos si në dispozitivin e këtij vendimi.')
    expect(all[15]).toBe('Me rastin e pagesës së gjobës, një kopje e fletëpagesës i dorëzohet Inspektoratit Komunal në Komunën e Vushtrrisë.')
    expect(all[16]).toBe('Bashkëngjitur me vendim mund të gjeni foto-dëshmitë e vendit të ngjarjes.')
    expect(all[17]).toBe('Këshillë Juridike: Kundër këtij vendimi, pala e pakënaqur mund të ushtrojë ankesë brenda 8 ditëve pranë Komisionit.')
    expect(all[18]).toBe('1x1 Palës\n1x1 Arkivës\nInspektorati Komunal:\nKVU 0019  ______________')
    expect(all[19]).toBe('Vërejtje: Nëse gjoba paguhet në afat prej 15 ditësh nga dita e shqiptimit, paguan vetëm 50%.')
  })

  it('marks the bold, italic and underlined parts', () => {
    const blocks = buildDocument(A, TEMPLATE)
    const byId = Object.fromEntries(blocks.map((b) => [b.id, b]))
    expect(byId['pika-gjoba'].runs[0]).toMatchObject({ t: 'Shqiptohet gjoba', b: true })
    expect(byId['pika-gjoba'].after[0]).toMatchObject({ i: true })
    expect(byId.fletepagesa.runs[0]).toMatchObject({ i: true, u: true })
    expect(byId.keshilla.runs[0]).toMatchObject({ t: 'Këshillë Juridike:', b: true })
    expect(byId.verejtje.runs[0]).toMatchObject({ t: 'Vërejtje:', b: true, u: true })
  })

  it('omits the invoice line and the photo line when there are none', () => {
    const blocks = buildDocument({ ...A, nr_fatures: '', foto_bashkangjitur: false }, TEMPLATE)
    expect(blocks.find((b) => b.id === 'pika-gjoba').after).toBeNull()
    expect(blocks.some((b) => b.id === 'foto')).toBe(false)
  })

  it('scenario D inserts the non-compliance point and the attachment line (points 1–4)', () => {
    const d = {
      ...A, skenari: 'D', d_veprimi: 'pjeserisht', d_pershkrimi: 'mallrat janë larguar vetëm pjesërisht', pv_meparshem_nr: 'PV-2026-0002',
      pv_meparshem_data: '2026-12-01',
      pala: { forma: 'SHPK', biznesi: 'Dardania', nrb: '811234567', rruga: 'Dëshmorët', seli: 'Vushtrri', pergjegjesi: 'Besnik Hoxha', nr_personal: '1006543229', urdhresa: 'largimin e mallrave nga trotuari' },
    }
    const blocks = buildDocument(d, TEMPLATE)
    const points = blocks.filter((b) => b.kind === 'point').map((b) => [b.id, b.number])
    expect(points).toEqual([['pika-pala', 1], ['pika-mosrespektimi', 2], ['pika-gjoba', 3], ['pika-fuqia', 4]])
    const ids = blocks.map((b) => b.id)
    expect(ids.indexOf('bashkengjitur-pv')).toBe(ids.indexOf('pika-fuqia') - 1)
    expect(blockText(blocks[ids.indexOf('pika-mosrespektimi')])).toBe('Gjatë kontrollit inspektues është konstatuar se ' +
      'subjekti ka vepruar vetëm pjesërisht në zbatimin e urdhëresës së dhënë me procesverbal, mallrat janë larguar vetëm ' +
      'pjesërisht, gjë që paraqet mosrespektim të urdhrit zyrtar të organit kompetent.')
    expect(blockText(blocks[ids.indexOf('bashkengjitur-pv')])).toBe('Bashkëngjitur këtij vendimi e keni: procesverbalin ' +
      'inspektues nr. PV-2026-0002 i dt. 01.12.2026 dhe foto.')
    expect(blockText(blocks[ids.indexOf('pika-pala')])).toBe('Kundër subjektit afarist SHPK "Dardania" (me NRB/Nr. fiskal ' +
      '811234567), rr. Dëshmorët, me seli në Vushtrri, pronar/përgjegjës Besnik Hoxha (me nr. letërnjoftimi të Republikës ' +
      'së Kosovës 1006543229), pasi ekziston dyshimi i bazuar se i njëjti ka kryer kundërvajtje duke mos e zbatuar ' +
      'urdhëresën e Inspektoratit Komunal të lëshuar përmes procesverbalit inspektues, për largimin e mallrave nga ' +
      'trotuari, në kundërshtim me Rregulloren për Shërbimet Publike Komunale Nr. 155/13.')
  })

  it('the parties of scenarios B and C', () => {
    const vehicle = { lloji: 'Veturë', marka: 'VW Golf', ngjyra: 'e zezë', targat: '01-123-AB', vin: 'WVWZZZ1JZXW000001', regjistrim_deri: '2027-03-15' }
    const b = partyRuns({ skenari: 'B', pala: { biznesi: 'Transporti', forma: 'SHPK', nrb: '811000111', adresa_selise: 'Rr. Adem Jashari' }, automjeti: vehicle })
    expect(b.map((r) => r.t).join('')).toMatch(/^Kundër pronarit "Transporti" SHPK me nr\. biznesi 811000111, adresa e selisë Rr\. Adem Jashari, pronar i automjetit Veturë VW Golf me ngjyrë e zezë, NIA WVWZZZ1JZXW000001 dhe me targa të regjistrimit 01-123-AB, sepse/)
    const c = partyRuns({ skenari: 'C', pala: { emri: 'Drita', mbiemri: 'Berisha', vendbanimi: 'Pantinë', nr_personal: '1006543229' }, automjeti: vehicle })
    expect(c.map((r) => r.t).join('')).toMatch(/^Kundër Drita Berisha, me banim në Pantinë, pronar i automjetit Veturë VW Golf, ngjyrë e zezë, me nr\. të targave 01-123-AB, numri identifikues i automjetit WVWZZZ1JZXW000001, me regjistrim deri më 15\.03\.2027, me nr\. personal 1006543229, sepse/)
    const short = partyRuns({ skenari: 'C', pala: { emri: 'Drita', mbiemri: 'Berisha', vendbanimi: 'Pantinë' }, automjeti: { ...vehicle, regjistrim_deri: '' } })
    expect(short.map((r) => r.t).join('')).not.toMatch(/regjistrim|nr\. personal/)
  })

  it('never doubles the street prefix ("rr. Rr. Dëshmorët 5" before)', () => {
    expect(['Rr. Dëshmorët 5', 'rr Dëshmorët', 'Rruga Dëshmorët', 'Dëshmorët', 'Rrugica e Re'].map(streetName))
      .toEqual(['Dëshmorët 5', 'Dëshmorët', 'Dëshmorët', 'Dëshmorët', 'Rrugica e Re'])
    const d = partyRuns({ skenari: 'D', pala: { rruga: 'Rr. Dëshmorët 5' } }).map((r) => r.t).join('')
    expect(d).toContain('), rr. Dëshmorët 5, me seli')
    const a = partyRuns({ skenari: 'A', pala: { rruga: 'Rruga Dëshmorët' } }).map((r) => r.t).join('')
    expect(a).toContain('në rrugën "Dëshmorët"')
  })

  it('shows a missing value as a marked line', () => {
    const runs = partyRuns({ skenari: 'A', pala: { emri: 'Besnik' } })
    expect(runs.filter((r) => r.missing).map((r) => r.field)).toEqual(['pala.mbiemri', 'pala.nr_personal', 'pala.vendbanimi', 'pala.rruga'])
  })

  it('the print reminder and the pages', () => {
    expect(copiesNote(TEMPLATE)).toBe('2 kopje: 1x1 Palës, 1x1 Arkivës')
    expect(paginate([['a', 500], ['b', 400], ['c', 100], ['d', 960]], 960, [])).toEqual([['a', 'b'], ['c'], ['d']])
    expect(paginate([['a', 1200]], 960)).toEqual([['a']])
    // page 2 always opens with the payment-slip note, even when page 1 has room left
    expect(paginate([['baza', 300], ['andaj', 100], ['fletepagesa', 50], ['verejtje', 60]], 960)).toEqual([['baza', 'andaj'], ['fletepagesa', 'verejtje']])
    // a long reasoning that already flowed onto page 2: the note follows it on page 2 (no page 3 for one line)
    expect(paginate([['a', 900], ['b', 300], ['fletepagesa', 50], ['verejtje', 60]], 960)).toEqual([['a'], ['b', 'fletepagesa', 'verejtje']])
    // and page 2 still breaks onto page 3 only when it is full
    expect(paginate([['a', 900], ['b', 900], ['fletepagesa', 100]], 960)).toEqual([['a'], ['b'], ['fletepagesa']])
  })
})
