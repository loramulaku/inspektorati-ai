import { STATUS_TONES, SUBCATEGORY_KEYS } from '../../labels'

/* "Harta e ankesave" (STEP 32): the four status groups of the map, their colours and glyphs,
   and the icon of each subcategory. The colours are the app's own status colours (STEP 27):
   amber = waiting, teal = in progress, green = closed, slate = cancelled. A status is never shown
   by colour alone: every marker also carries the group's glyph, and the words are in the legend,
   the tooltip, the list and the drawer. */

export const GROUPS = ['pritje', 'proces', 'mbyllur', 'anuluar']

/* STEP 37: every map starts at the municipality building (GET /harta/vendet → komuna, the OSM
   townhall), at a zoom that shows the town; every route (Google Maps) starts there too. */
export const KOMUNA_ZOOM = 14

const GROUP_OF_TONE = { amber: 'pritje', teal: 'proces', green: 'mbyllur', neutral: 'anuluar', red: 'proces' }

/** The map's status group of a request status (e_re → pritje, caktuar → proces, …). */
export function statusGroup(status) {
  return GROUP_OF_TONE[STATUS_TONES.kerkesa[status] ?? 'neutral']
}

export const GROUP_COLOR = { pritje: '#b45309', proces: '#0d9488', mbyllur: '#15803d', anuluar: '#64748b' }
export const GROUP_TONE = { pritje: 'amber', proces: 'teal', mbyllur: 'green', anuluar: 'neutral' }

/* lucide icon names (lucide-react/icons/<name>) */
export const GROUP_GLYPH = { pritje: 'clock', proces: 'arrow-right', mbyllur: 'check', anuluar: 'x' }

export const SUBCATEGORY_ICON = {
  uje: 'droplets',
  mbeturina: 'trash-2',
  rruge: 'construction',
  gjelberim: 'trees',
  kafshe: 'paw-print',
  parkim: 'square-parking',
  transport: 'bus',
  reklama: 'megaphone',
  varreza: 'flower-2',
  ngrohje: 'flame',
  ndricim: 'lightbulb',
  tregje: 'store',
  tjera: 'circle-ellipsis',
}

export const SUBCATEGORIES = Object.keys(SUBCATEGORY_ICON)

/** The subcategory key of a stored subcategory name ("Ujë & Kanalizim" → "uje"); "tjera" when none. */
export function subcategoryKey(name) {
  const key = SUBCATEGORY_KEYS[name]
  return key && key !== 'sektori' ? key : 'tjera'
}

/** The marker image id: group, subcategory, exact (e) or approximate (a). */
export function markerId(group, subcategory, approximate) {
  return `m-${group}-${subcategory}-${approximate ? 'a' : 'e'}`
}

export const LAYERS = ['pikat', 'grumbuj', 'nxehtesia', 'fshatrat']

/* the village layer: a 5-step teal scale (lightest = fewest complaints) */
export const VILLAGE_SCALE = ['#e0f5f3', '#99e0d6', '#4fc3b3', '#0d9488', '#0f5e57']

/* the heatmap: teal → orange → red */
export const HEAT_COLORS = ['#0d9488', '#f59e0b', '#dc2626']

export const PERIODS = ['7d', '30d', '6m', 'custom']
