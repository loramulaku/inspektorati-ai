import { describe, expect, it } from 'vitest'
import i18n from '../../i18n'
import {
  bucketLabel,
  canExtend,
  deadlineTone,
  exportName,
  filterParams,
  formFromRow,
  patchFromForm,
  searchRows,
  shortDate,
  yesNo,
} from './helpers'

const ROW = {
  id: 4,
  burimi: 'kerkese',
  numri_protokollit: null,
  lloji_parashtreses: { id: 5, emri: 'Afat i përgjithshëm (45 ditë)' },
  afati_dite: 45,
  data_fillimit: '2026-10-10',
  rezultati: 'ne_proces',
  data_perfundimit: null,
  numri_references_dokumentit: null,
  zyrtari: null,
  afati_fillestar: '2026-11-24',
  afat_shtyrje_data: null,
}

const sq = i18n.getFixedT('sq')

describe('formatting', () => {
  it('shows ISO dates as dd.mm.yyyy', () => {
    expect(shortDate('2026-10-06')).toBe('06.10.2026')
    expect(shortDate(null)).toBe('—')
  })

  it('labels deadline categories and yes / no', () => {
    expect(bucketLabel(sq, 7)).toBe('7 ditë')
    expect(bucketLabel(sq, 'te_tjera')).toBe('Të tjera')
    expect([yesNo(sq, true), yesNo(sq, false), yesNo(sq, null)]).toEqual(['Po', 'Jo', '—'])
  })

  it('colours near and overdue deadlines', () => {
    expect([deadlineTone('kaluar'), deadlineTone('afer'), deadlineTone('ne_afat'), deadlineTone(null)]).toEqual(['red', 'amber', null, null])
  })
})

describe('filters and exports', () => {
  it('drops empty filters', () => {
    expect(filterParams({ nga: '2026-10-01', deri: '', lloji: '', statusi: 'miratuar', brenda_afatit: null })).toEqual({
      nga: '2026-10-01',
      statusi: 'miratuar',
    })
  })

  it('names export files after the period', () => {
    expect(exportName('evidenca', { nga: '2026-10-01', deri: '2026-10-31' }, 'xlsx')).toBe('evidenca_2026-10-01_2026-10-31.xlsx')
    expect(exportName('raporti', { nga: '2026-10-01' }, 'pdf')).toBe('raporti_2026-10-01_sot.pdf')
    expect(exportName('evidenca', {}, 'pdf')).toBe('evidenca.pdf')
  })
})

describe('the edit form', () => {
  it('sends nothing when nothing changed', () => {
    expect(patchFromForm(formFromRow(ROW), ROW)).toEqual({})
  })

  it('sends only the changed fields, in the API types', () => {
    const form = { ...formFromRow(ROW), numri_protokollit: ' 13/31551/26 ', lloji_parashtreses_id: '1', afati_dite: '7' }
    expect(patchFromForm(form, ROW)).toEqual({ numri_protokollit: '13/31551/26', lloji_parashtreses_id: 1, afati_dite: 7 })
  })

  it('a decision carries its end date and officer', () => {
    const form = { ...formFromRow(ROW), rezultati: 'miratuar', data_perfundimit: '2026-11-20', zyrtari_vendosi_id: '3' }
    expect(patchFromForm(form, ROW)).toEqual({ rezultati: 'miratuar', data_perfundimit: '2026-11-20', zyrtari_vendosi_id: 3 })
  })

  it('reopening sends only the result', () => {
    const decided = { ...ROW, rezultati: 'miratuar', data_perfundimit: '2026-11-20', zyrtari: { id: 3, emri: 'A', mbiemri: 'B' } }
    expect(patchFromForm({ ...formFromRow(decided), rezultati: 'ne_proces' }, decided)).toEqual({ rezultati: 'ne_proces' })
  })

  it('the extension is sent with its reason', () => {
    const form = { ...formFromRow(ROW), afat_shtyrje_data: '2026-12-10', afat_shtyrje_arsye: ' Ekspertizë ' }
    expect(patchFromForm(form, ROW)).toEqual({ afat_shtyrje_data: '2026-12-10', afat_shtyrje_arsye: 'Ekspertizë' })
  })

  it('the extension is offered once, while open and within the initial deadline', () => {
    expect(canExtend(ROW, '2026-11-24')).toBe(true)
    expect(canExtend(ROW, '2026-11-25')).toBe(false)
    expect(canExtend({ ...ROW, afat_shtyrje_data: '2026-12-01' }, '2026-11-01')).toBe(false)
    expect(canExtend({ ...ROW, rezultati: 'miratuar' }, '2026-11-01')).toBe(false)
  })
})

describe('searchRows (STEP 44, the full register)', () => {
  const rows = [
    { ...ROW, id: 1, numri_gjurmimit: 'VU-2026-0001', parashtruesi: 'Arbër Çitaku', pershkrimi: 'Zhurmë nga lokali' },
    { ...ROW, id: 2, numri_gjurmimit: 'VU-2026-0002', parashtruesi: 'Vesa Krasniqi', pershkrimi: 'Parkim në trotuar', zyrtari: { emri: 'Driton', mbiemri: 'Shala' } },
  ]
  it('keeps every row for an empty search', () => {
    expect(searchRows(rows, '  ')).toHaveLength(2)
  })
  it('matches every word, ignoring case and the Albanian letters', () => {
    expect(searchRows(rows, 'citaku zhurme').map((row) => row.id)).toEqual([1])
    expect(searchRows(rows, 'VU-2026-0002').map((row) => row.id)).toEqual([2])
    expect(searchRows(rows, 'shala').map((row) => row.id)).toEqual([2])
    expect(searchRows(rows, 'arbër parkim')).toEqual([])
  })
})
