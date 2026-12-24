import { __iconData as arrowRight } from 'lucide-react/icons/arrow-right'
import { __iconData as bus } from 'lucide-react/icons/bus'
import { __iconData as check } from 'lucide-react/icons/check'
import { __iconData as circleEllipsis } from 'lucide-react/icons/circle-ellipsis'
import { __iconData as clock } from 'lucide-react/icons/clock'
import { __iconData as construction } from 'lucide-react/icons/construction'
import { __iconData as droplets } from 'lucide-react/icons/droplets'
import { __iconData as flame } from 'lucide-react/icons/flame'
import { __iconData as flower2 } from 'lucide-react/icons/flower-2'
import { __iconData as landmark } from 'lucide-react/icons/landmark'
import { __iconData as lightbulb } from 'lucide-react/icons/lightbulb'
import { __iconData as megaphone } from 'lucide-react/icons/megaphone'
import { __iconData as pawPrint } from 'lucide-react/icons/paw-print'
import { __iconData as squareParking } from 'lucide-react/icons/square-letter-p'
import { __iconData as store } from 'lucide-react/icons/store'
import { __iconData as trash2 } from 'lucide-react/icons/trash'
import { __iconData as trees } from 'lucide-react/icons/trees'
import { __iconData as x } from 'lucide-react/icons/x'
import { GROUPS, GROUP_COLOR, GROUP_GLYPH, SUBCATEGORIES, SUBCATEGORY_ICON, markerId } from './constants'

/* The map markers (STEP 32), drawn once from the same lucide icons as the rest of the app:
   an SVG per status group × subcategory × exact/approximate, rasterised from a data: URL (no
   network) and given to MapLibre as an image. The same SVG is shown as <img> in the list and
   the legend, so all three always look alike. */

const ICONS = {
  'arrow-right': arrowRight, bus, check, 'circle-ellipsis': circleEllipsis, clock, construction, droplets,
  flame, 'flower-2': flower2, lightbulb, megaphone, 'paw-print': pawPrint, 'square-parking': squareParking,
  store, 'trash-2': trash2, trees, x, landmark,
}

export const MARKER_BOX = 36 // logical px: the 28 px circle + room for the badge and the shadow
const PIXEL_RATIO = 2

function iconShapes(name) {
  return ICONS[name].node
    .map(([tag, attrs]) => {
      const text = Object.entries(attrs)
        .filter(([key]) => key !== 'key')
        .map(([key, value]) => `${key}="${value}"`)
        .join(' ')
      return `<${tag} ${text}/>`
    })
    .join('')
}

function icon(name, x0, y0, size, color, width) {
  const scale = size / 24
  return `<g transform="translate(${x0} ${y0}) scale(${scale})" fill="none" stroke="${color}" stroke-width="${width / scale}" stroke-linecap="round" stroke-linejoin="round">${iconShapes(name)}</g>`
}

/** The SVG of one marker: a round marker in the status colour with the subcategory icon and the
    status glyph; an approximate one is hollow with a dashed ring. */
export function markerSvg(group, subcategory, approximate, px = MARKER_BOX) {
  const color = GROUP_COLOR[group]
  const body = approximate
    ? `<circle cx="18" cy="18" r="12.5" fill="#ffffff" stroke="${color}" stroke-width="2.2" stroke-dasharray="3.2 2.4"/>`
    : `<circle cx="18" cy="18" r="13" fill="${color}" stroke="#ffffff" stroke-width="2"/>`
  return [
    `<svg xmlns="http://www.w3.org/2000/svg" width="${px}" height="${px}" viewBox="0 0 ${MARKER_BOX} ${MARKER_BOX}">`,
    '<defs><filter id="s" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="1.1"/></filter></defs>',
    '<circle cx="18" cy="19.2" r="13.4" fill="#0f172a" opacity="0.22" filter="url(#s)"/>',
    body,
    icon(SUBCATEGORY_ICON[subcategory] ?? SUBCATEGORY_ICON.tjera, 11, 11, 14, approximate ? color : '#ffffff', 2),
    `<circle cx="29" cy="29" r="6.6" fill="#ffffff" stroke="${color}" stroke-width="1.3"/>`,
    icon(GROUP_GLYPH[group], 25.4, 25.4, 7.2, color, 1.9),
    '</svg>',
  ].join('')
}

export function svgUrl(svg) {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
}

const urls = new Map()

/** A data: URL of a marker for <img> (cached). */
export function markerUrl(group, subcategory, approximate) {
  const id = markerId(group, subcategory, approximate)
  if (!urls.has(id)) urls.set(id, svgUrl(markerSvg(group, subcategory, approximate)))
  return urls.get(id)
}

/** A status glyph alone (legend, chips, list), as a data: URL. */
export function glyphUrl(group, size = 14) {
  const color = GROUP_COLOR[group]
  return svgUrl(
    `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 16 16">` +
      `<circle cx="8" cy="8" r="7.2" fill="${color}"/>${icon(GROUP_GLYPH[group], 3.6, 3.6, 8.8, '#ffffff', 2.1)}</svg>`,
  )
}

/** A subcategory icon alone in ink, for the legend. */
export function subcategoryIconUrl(subcategory, color = '#475569') {
  return svgUrl(
    `<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16">${icon(SUBCATEGORY_ICON[subcategory], 1, 1, 14, color, 1.8)}</svg>`,
  )
}

function rasterise(svg, px) {
  return new Promise((resolve, reject) => {
    const image = new Image(px, px)
    image.onload = () => resolve(image)
    image.onerror = reject
    image.src = svgUrl(svg)
  })
}

/** Give MapLibre every marker image (4 groups × 13 subcategories × exact/approximate). */
export async function addMarkerImages(map) {
  const px = MARKER_BOX * PIXEL_RATIO
  const jobs = []
  for (const group of GROUPS) {
    for (const subcategory of SUBCATEGORIES) {
      for (const approximate of [false, true]) {
        const id = markerId(group, subcategory, approximate)
        if (map.hasImage(id)) continue
        jobs.push(
          rasterise(markerSvg(group, subcategory, approximate, px), px).then((image) => {
            if (!map.hasImage(id)) map.addImage(id, image, { pixelRatio: PIXEL_RATIO })
          }),
        )
      }
    }
  }
  await Promise.all(jobs)
}

/** The municipality building on every map (STEP 37): a navy square with the landmark icon. */
export function komunaSvg(px = 30) {
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${px}" height="${px}" viewBox="0 0 30 30" aria-hidden="true">` +
    '<rect x="2" y="2" width="26" height="26" rx="7" fill="#1e3a8a" stroke="#ffffff" stroke-width="2"/>' +
    `${icon('landmark', 7, 7, 16, '#ffffff', 2)}</svg>`
}

/** The landmark icon alone (the "Qendro te Komuna" button). */
export function komunaIconSvg(size = 16, color = 'currentColor') {
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" aria-hidden="true">${icon('landmark', 0, 0, size, color, 2)}</svg>`
}

/** A cluster: a navy circle with the count and a thin ring split by the status mix. */
export function clusterSvg(counts, total) {
  const size = total >= 100 ? 52 : total >= 20 ? 42 : 34
  const ring = size / 2 - 1.5
  const circumference = 2 * Math.PI * ring
  let offset = 0
  const arcs = GROUPS.filter((group) => counts[group] > 0)
    .map((group) => {
      const length = (counts[group] / total) * circumference
      const arc = `<circle cx="${size / 2}" cy="${size / 2}" r="${ring}" fill="none" stroke="${GROUP_COLOR[group]}" stroke-width="3" stroke-dasharray="${length} ${circumference - length}" stroke-dashoffset="${-offset}" transform="rotate(-90 ${size / 2} ${size / 2})"/>`
      offset += length
      return arc
    })
    .join('')
  return {
    size,
    svg:
      `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" aria-hidden="true">` +
      `<circle cx="${size / 2}" cy="${size / 2}" r="${size / 2 - 0.5}" fill="#ffffff"/>${arcs}` +
      `<circle cx="${size / 2}" cy="${size / 2}" r="${size / 2 - 4}" fill="#0f172a"/></svg>`,
  }
}
