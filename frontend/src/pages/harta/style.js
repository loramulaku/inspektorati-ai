import { layers, namedFlavor } from '@protomaps/basemaps'

/* The basemap style of "Harta e ankesave" (STEP 32): the Protomaps layers over the local tile
   extract of Vushtrri (public/map/vushtrri.pmtiles), coloured with the app's design tokens.
   Everything is served by the app itself: tiles, glyphs (public/map/fonts, Noto Sans) — and no
   sprite, because the layers that need one (POIs, road shields, one-way arrows) are left out. */

export const REGULAR = 'Noto Sans Regular'
export const MEDIUM = 'Noto Sans Medium'
const ITALIC = 'Noto Sans Italic'

const LIGHT = {
  ...namedFlavor('light'),
  background: '#eef1f5',
  earth: '#eef1f5',
  park_a: '#e4ece7',
  park_b: '#e4ece7',
  wood_a: '#e5ece7',
  wood_b: '#e5ece7',
  scrub_a: '#e8eeea',
  scrub_b: '#e8eeea',
  hospital: '#eceef3',
  industrial: '#e9ecf1',
  school: '#eceef3',
  pedestrian: '#f4f6f9',
  sand: '#eef0f2',
  beach: '#eef0f2',
  zoo: '#e4ece7',
  military: '#e9ecf1',
  aerodrome: '#e9ecf1',
  runway: '#ffffff',
  glacier: '#f4f6f9',
  water: '#cfe3f3',
  pier: '#e3e8ee',
  buildings: '#e1e6ed',
  railway: '#cbd5e1',
  boundaries: '#cbd5e1',
  highway: '#ffffff',
  highway_casing_early: '#d3dae4',
  highway_casing_late: '#d3dae4',
  major: '#ffffff',
  major_casing_early: '#dbe1e8',
  major_casing_late: '#dbe1e8',
  link: '#ffffff',
  link_casing: '#dbe1e8',
  minor_a: '#ffffff',
  minor_b: '#ffffff',
  minor_casing: '#e2e7ee',
  minor_service: '#fafbfc',
  minor_service_casing: '#e6eaf0',
  other: '#f7f9fb',
  tunnel_highway: '#f4f6f9',
  tunnel_major: '#f4f6f9',
  tunnel_minor: '#f4f6f9',
  tunnel_link: '#f4f6f9',
  tunnel_other: '#f4f6f9',
  bridges_highway: '#ffffff',
  bridges_major: '#ffffff',
  bridges_minor: '#ffffff',
  bridges_link: '#ffffff',
  bridges_other: '#ffffff',
  roads_label_minor: '#94a3b8',
  roads_label_minor_halo: '#ffffff',
  roads_label_major: '#64748b',
  roads_label_major_halo: '#ffffff',
  ocean_label: '#7aa7c7',
  subplace_label: '#64748b',
  subplace_label_halo: '#ffffff',
  city_label: '#334155',
  city_label_halo: '#ffffff',
  state_label: '#94a3b8',
  state_label_halo: '#ffffff',
  country_label: '#94a3b8',
  address_label: '#94a3b8',
  address_label_halo: '#ffffff',
  landcover: {
    barren: '#eef0f2',
    farmland: '#eef1f5',
    forest: '#e3ebe6',
    glacier: '#f4f6f9',
    grassland: '#e8eeea',
    scrub: '#e8eeea',
    urban_area: '#e9ecf1',
  },
  regular: REGULAR,
  bold: MEDIUM,
  italic: ITALIC,
}

const DARK = {
  ...namedFlavor('dark'),
  background: '#0f172a',
  earth: '#0f172a',
  park_a: '#122438',
  park_b: '#122438',
  wood_a: '#11223a',
  wood_b: '#11223a',
  scrub_a: '#13213a',
  scrub_b: '#13213a',
  hospital: '#151f35',
  industrial: '#151f35',
  school: '#151f35',
  pedestrian: '#18223a',
  sand: '#151f35',
  beach: '#151f35',
  zoo: '#122438',
  military: '#151f35',
  aerodrome: '#151f35',
  runway: '#334155',
  glacier: '#18223a',
  water: '#0b2a3f',
  pier: '#1e293b',
  buildings: '#1a2539',
  railway: '#334155',
  boundaries: '#334155',
  highway: '#3b4a61',
  highway_casing_early: '#0f172a',
  highway_casing_late: '#0f172a',
  major: '#334155',
  major_casing_early: '#0f172a',
  major_casing_late: '#0f172a',
  link: '#334155',
  link_casing: '#0f172a',
  minor_a: '#243147',
  minor_b: '#243147',
  minor_casing: '#0f172a',
  minor_service: '#1e293b',
  minor_service_casing: '#0f172a',
  other: '#1e293b',
  tunnel_highway: '#1e293b',
  tunnel_major: '#1e293b',
  tunnel_minor: '#1e293b',
  tunnel_link: '#1e293b',
  tunnel_other: '#1e293b',
  bridges_highway: '#3b4a61',
  bridges_major: '#334155',
  bridges_minor: '#243147',
  bridges_link: '#334155',
  bridges_other: '#1e293b',
  roads_label_minor: '#64748b',
  roads_label_minor_halo: '#0f172a',
  roads_label_major: '#94a3b8',
  roads_label_major_halo: '#0f172a',
  ocean_label: '#4b7a99',
  subplace_label: '#94a3b8',
  subplace_label_halo: '#0f172a',
  city_label: '#e2e8f0',
  city_label_halo: '#0f172a',
  state_label: '#64748b',
  state_label_halo: '#0f172a',
  country_label: '#64748b',
  address_label: '#64748b',
  address_label_halo: '#0f172a',
  landcover: {
    barren: '#141e33',
    farmland: '#0f172a',
    forest: '#112238',
    glacier: '#18223a',
    grassland: '#122036',
    scrub: '#122036',
    urban_area: '#151f35',
  },
  regular: REGULAR,
  bold: MEDIUM,
  italic: ITALIC,
}

export const THEMES = { light: LIGHT, dark: DARK }

/* the overlay colours of each theme: the veil outside the municipality and its boundary */
export const OVERLAY = {
  light: { veil: '#f4f6f9', veilOpacity: 0.75, line: '#0f172a', halo: '#0f172a', haloOpacity: 0.08, town: '#0f172a', village: '#475569', labelHalo: '#ffffff' },
  dark: { veil: '#0b1120', veilOpacity: 0.65, line: '#94a3b8', halo: '#94a3b8', haloOpacity: 0.12, town: '#f1f5f9', village: '#a7b4c8', labelHalo: '#0f172a' },
}

// left out: they need a sprite (icons) or add noise to a minimal map
const LEFT_OUT = new Set([
  'pois', 'roads_shields', 'roads_oneway', 'address_label', 'places_country', 'places_region',
  'earth_label_islands', 'water_label_ocean', 'boundaries_country',
  // the town and village names come from our own OSM data instead (always the Albanian name)
  'places_locality',
])

const NAME = ['coalesce', ['get', 'name:sq'], ['get', 'name']]

function labelFont(id) {
  if (id.startsWith('water')) return [ITALIC]
  if (id === 'places_locality' || id === 'roads_labels_major') return [MEDIUM]
  return [REGULAR]
}

export function origin() {
  return typeof window === 'undefined' ? '' : window.location.origin
}

/** The basemap's source (its errors are the map's "tiles" problem). */
export const BASEMAP = 'protomaps'

/** The full MapLibre style of the basemap in the given theme ('light' or 'dark'). */
export function basemapStyle(theme = 'light') {
  const base = layers(BASEMAP, THEMES[theme], { lang: 'en' })
    .filter((layer) => !LEFT_OUT.has(layer.id))
    .map((layer) => {
      if (!layer.layout?.['text-field']) return layer
      // Albanian names (name:sq when the data has it, else the local name) in the local fonts
      return { ...layer, layout: { ...layer.layout, 'text-field': NAME, 'text-font': labelFont(layer.id) } }
    })
  return {
    version: 8,
    glyphs: `${origin()}/map/fonts/{fontstack}/{range}.pbf`,
    sources: {
      [BASEMAP]: {
        type: 'vector',
        url: `pmtiles://${origin()}/map/vushtrri.pmtiles`,
        attribution: '<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a> · <a href="https://protomaps.com" target="_blank" rel="noopener">Protomaps</a>',
      },
    },
    layers: base,
  }
}
