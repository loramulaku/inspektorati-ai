import * as maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { Protocol } from 'pmtiles'
import { useEffect, useImperativeHandle, useRef, useState } from 'react'
import { GROUPS, HEAT_COLORS, KOMUNA_ZOOM, VILLAGE_SCALE } from './constants'
import { addMarkerImages, clusterSvg, komunaIconSvg, komunaSvg } from './markers'
import { caseFeatures, komuna, outsideMask, polygonsOf } from './geo'
import { MAP_TIMEOUT, webglSupported } from './problem'
import { BASEMAP, MEDIUM, OVERLAY, REGULAR, basemapStyle } from './style'

/* The MapLibre map of "Harta e ankesave" (STEP 32). Everything it loads comes from the app:
   the tile extract, the glyphs, the places (GET /harta/vendet) and the cases. */

let workerSet = false
let protocol = null
function addProtocol() {
  if (!workerSet) {
    // MapLibre's worker, bundled by Vite next to the app (its own lookup breaks once bundled)
    maplibregl.setWorkerUrl(workerUrl)
    workerSet = true
  }
  if (protocol) return
  protocol = new Protocol()
  maplibregl.addProtocol('pmtiles', protocol.tile)
}

/** pmtiles remembers a failed read of the basemap file for the page's whole life (its cache keeps
    the rejected promise): after a failure the next map starts with a fresh protocol. */
function resetProtocol() {
  maplibregl.removeProtocol('pmtiles')
  protocol = null
}

const FOCUS_ZOOM = 15.5
const EMPTY = { type: 'FeatureCollection', features: [] }
const POINT_LAYERS = ['rastet', 'rastet-zgjedhur', 'grumbuj-pika']

/** The municipality building on the map (STEP 37): a marker that never takes a click (a click
    there still places a pin), with its name for a screen reader. */
function addKomuna(map, seat) {
  const element = document.createElement('div')
  element.className = 'harta-komuna'
  element.dataset.testid = 'komuna-marker'
  element.setAttribute('role', 'img')
  element.setAttribute('aria-label', seat.emri)
  element.style.pointerEvents = 'none'
  element.innerHTML = komunaSvg()
  return new maplibregl.Marker({ element }).setLngLat([seat.lng, seat.lat]).addTo(map)
}

/** "Qendro te Komuna" (STEP 37): a map control that flies back to the municipality building. */
function komunaControl(text, onClick) {
  let box = null
  return {
    onAdd() {
      box = document.createElement('div')
      box.className = 'maplibregl-ctrl maplibregl-ctrl-group'
      const button = document.createElement('button')
      button.type = 'button'
      button.title = text
      button.setAttribute('aria-label', text)
      button.dataset.testid = 'komuna-center'
      button.className = 'harta-komuna-button'
      button.innerHTML = komunaIconSvg(16, '#1e3a8a')
      button.addEventListener('click', onClick)
      box.appendChild(button)
      return box
    },
    onRemove() {
      box?.remove()
    },
  }
}

function villageColor(index, count) {
  if (count <= 1) return VILLAGE_SCALE[0]
  return VILLAGE_SCALE[Math.round((index * (VILLAGE_SCALE.length - 1)) / (count - 1))]
}

/** The villages with their class on the village layer (0 = no cases). */
function villageFeatures(places, villages) {
  if (!places) return EMPTY
  return {
    type: 'FeatureCollection',
    features: places.fshatrat.features.map((feature, index) => ({
      ...feature,
      id: index,
      properties: {
        emri: feature.properties.emri,
        llogaritur: feature.properties.burimi === 'llogaritur',
        ngjyra: villageColor(villages.classOf(feature.properties.emri), villages.ranges.length),
      },
    })),
  }
}

function bounds(box) {
  const [west, south, east, north] = box
  return [[west, south], [east, north]]
}

function addOverlays(map, theme, places) {
  const colors = OVERLAY[theme]
  map.addSource('maska', { type: 'geojson', data: outsideMask(places.kufiri) })
  map.addSource('kufiri', { type: 'geojson', data: places.kufiri })
  map.addSource('fshatrat', { type: 'geojson', data: EMPTY })
  map.addSource('rastet', { type: 'geojson', data: EMPTY })
  map.addSource('rastet-grumbuj', {
    type: 'geojson',
    data: EMPTY,
    cluster: true,
    clusterRadius: 46,
    clusterMaxZoom: 15,
    clusterProperties: Object.fromEntries(GROUPS.map((group) => [group, ['+', ['case', ['==', ['get', 'grupi'], group], 1, 0]]])),
  })

  map.addLayer({ id: 'fshatrat-fill', type: 'fill', source: 'fshatrat', layout: { visibility: 'none' },
    paint: { 'fill-color': ['get', 'ngjyra'], 'fill-opacity': ['case', ['boolean', ['feature-state', 'hover'], false], 0.92, 0.72] } })
  // a village border OSM has is solid; one computed by us (scripts/build_map_data.py) is dashed
  const border = { 'line-color': theme === 'dark' ? '#cbd5e1' : '#334155', 'line-opacity': theme === 'dark' ? 0.55 : 0.6,
    'line-width': ['case', ['boolean', ['feature-state', 'hover'], false], 2.4, 1.1] }
  map.addLayer({ id: 'fshatrat-line', type: 'line', source: 'fshatrat', filter: ['!', ['get', 'llogaritur']], layout: { visibility: 'none' },
    paint: border })
  map.addLayer({ id: 'fshatrat-line-llogaritur', type: 'line', source: 'fshatrat', filter: ['get', 'llogaritur'], layout: { visibility: 'none' },
    paint: { ...border, 'line-dasharray': [2.2, 1.8] } })
  map.addLayer({ id: 'maska', type: 'fill', source: 'maska', paint: { 'fill-color': colors.veil, 'fill-opacity': colors.veilOpacity } })
  map.addLayer({ id: 'kufiri-halo', type: 'line', source: 'kufiri',
    paint: { 'line-color': colors.halo, 'line-opacity': colors.haloOpacity, 'line-width': ['interpolate', ['linear'], ['zoom'], 10, 6, 15, 10], 'line-blur': 2 } })
  map.addLayer({ id: 'kufiri', type: 'line', source: 'kufiri', layout: { 'line-join': 'round' },
    paint: { 'line-color': colors.line, 'line-width': ['interpolate', ['linear'], ['zoom'], 10, 1.4, 15, 2.4] } })
  map.addSource('vendbanimet', { type: 'geojson', data: {
    type: 'FeatureCollection',
    features: places.fshatrat.features.map((f) => ({
      type: 'Feature', geometry: { type: 'Point', coordinates: f.properties.qendra },
      properties: { emri: f.properties.emri, qytet: f.properties.lloji === 'town' },
    })),
  } })
  const label = (id, town, extra) => map.addLayer({ id, type: 'symbol', source: 'vendbanimet', filter: ['==', ['get', 'qytet'], town], ...extra,
    layout: {
      'text-field': ['get', 'emri'],
      'text-font': [town ? MEDIUM : REGULAR],
      'text-size': town ? ['interpolate', ['linear'], ['zoom'], 10, 13, 15, 18] : ['interpolate', ['linear'], ['zoom'], 11, 11, 15, 14],
      'text-padding': 4,
    },
    paint: { 'text-color': town ? colors.town : colors.village, 'text-halo-color': colors.labelHalo, 'text-halo-width': 1.6 } })
  label('vendbanimet-fshatrat', false, { minzoom: 11.2 })
  label('vendbanimet-qyteti', true, {})
  map.addLayer({ id: 'nxehtesia', type: 'heatmap', source: 'rastet', layout: { visibility: 'none' }, paint: {
    'heatmap-weight': 0.6,
    'heatmap-radius': ['interpolate', ['linear'], ['zoom'], 10, 12, 13, 22, 16, 40],
    'heatmap-intensity': ['interpolate', ['linear'], ['zoom'], 10, 0.4, 13, 0.85, 16, 1.3],
    'heatmap-opacity': 0.82,
    'heatmap-color': ['interpolate', ['linear'], ['heatmap-density'],
      0, 'rgba(13,148,136,0)', 0.12, 'rgba(13,148,136,0.45)', 0.4, HEAT_COLORS[0], 0.7, HEAT_COLORS[1], 1, HEAT_COLORS[2]],
  } })
  map.addLayer({ id: 'rastet-unaza', type: 'circle', source: 'rastet', filter: ['==', ['get', 'id'], -1],
    paint: { 'circle-radius': 22, 'circle-color': '#0d9488', 'circle-opacity': 0.35, 'circle-stroke-width': 1.5, 'circle-stroke-color': '#0d9488' } })
  const symbol = { 'icon-image': ['get', 'ikona'], 'icon-allow-overlap': true, 'icon-ignore-placement': true, 'symbol-z-order': 'viewport-y' }
  map.addLayer({ id: 'rastet', type: 'symbol', source: 'rastet', layout: symbol })
  map.addLayer({ id: 'grumbuj-pika', type: 'symbol', source: 'rastet-grumbuj', filter: ['!', ['has', 'point_count']], layout: { ...symbol, visibility: 'none' } })
  map.addLayer({ id: 'rastet-zgjedhur', type: 'symbol', source: 'rastet', filter: ['==', ['get', 'id'], -1], layout: { ...symbol, 'icon-size': 1.36 } })
}

const MODE_LAYERS = {
  pikat: ['rastet'],
  grumbuj: ['grumbuj-pika'],
  nxehtesia: ['nxehtesia'],
  fshatrat: ['fshatrat-fill', 'fshatrat-line', 'fshatrat-line-llogaritur'],
}

function setMode(map, mode) {
  for (const [key, ids] of Object.entries(MODE_LAYERS)) {
    for (const id of ids) {
      if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', key === mode ? 'visible' : 'none')
    }
  }
}

/** The teal pin of the picker / placement / mini-map (an SVG map pin, its tip on the point). */
function pinElement(draggable, text) {
  const element = document.createElement('div')
  element.className = 'harta-pin'
  element.dataset.testid = 'map-pin'
  if (draggable) {
    element.tabIndex = 0
    element.setAttribute('role', 'button')
  }
  if (text) element.setAttribute('aria-label', text)
  element.innerHTML = '<svg viewBox="0 0 32 42" width="32" height="42" aria-hidden="true"><path d="M16 1C7.7 1 1 7.6 1 15.8 1 27 16 41 16 41s15-14 15-25.2C31 7.6 24.3 1 16 1z" fill="#0d9488" stroke="#fff" stroke-width="2"/><circle cx="16" cy="15.5" r="5.5" fill="#fff"/></svg>'
  return element
}

const ARROWS = { ArrowUp: [0, 1], ArrowDown: [0, -1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] }

function tooltipNode(lines) {
  const box = document.createElement('div')
  lines.forEach(([text, className]) => {
    const line = document.createElement('div')
    line.textContent = text
    if (className) line.className = className
    box.appendChild(line)
  })
  return box
}

/**
 * props: places, cases, mode, theme, selectedId, villages {ranges, classOf, info(name)},
 * describe(case) → tooltip lines, label(key) → aria text, onSelect(id|null), onView(bounds),
 * onVillage(name), placing (director placement mode: crosshair + onPlace(lngLat)), ref.
 * pin {lng, lat} (a teal pin; draggable with pinDraggable: onPin(lngLat, moving) while / after it
 * moves, also with the arrow keys), start {center, zoom} or {bounds, maxZoom} (the first view instead of the
 * municipality building at KOMUNA_ZOOM; STEP 37). komunaButton: the "Qendro te Komuna" control (the map
 * page has its own in its controls).
 * onStatus(status): 'loading', then 'ready' once the basemap and the first tiles are drawn, or the
 * problem: 'webgl' (the browser cannot draw it), 'tiles' (the basemap failed to load), 'timeout'
 * (not loaded within MAP_TIMEOUT, e.g. MapLibre's worker never started). Remount (a new key) to retry.
 */
export default function MapView({
  ref, places, cases, mode, theme, selectedId, villages, describe, describeVillage, label, onSelect, onView,
  onVillage, onPlace, placing = false, interactive = true, padding, className = '',
  pin = null, pinDraggable = false, onPin, start, onStatus, komunaButton = true,
}) {
  const container = useRef(null)
  const mapRef = useRef(null)
  const ready = useRef(false)
  const latest = useRef({})
  latest.current = { cases, mode, selectedId, villages, describe, describeVillage, onSelect, onView, onVillage, onPlace, placing, theme, padding, onPin, onStatus }
  const pinMarker = useRef(null)
  const [loaded, setLoaded] = useState(false)
  const clusterMarkers = useRef(new Map())

  // create the map once (and again only if the places change)
  useEffect(() => {
    if (!places) return undefined
    const status = (value) => latest.current.onStatus?.(value)
    // without WebGL MapLibre cannot draw at all (and its constructor throws): say so
    if (!webglSupported()) {
      status('webgl')
      return undefined
    }
    addProtocol()
    const [west, south, east, north] = places.kufijte
    const seat = komuna(places)
    // the first view: the municipality building (STEP 37), or what the caller asks for
    const view = start?.bounds
      ? { bounds: start.bounds, fitBoundsOptions: { padding: 40, maxZoom: start.maxZoom ?? FOCUS_ZOOM } }
      : { center: start?.center ?? [seat.lng, seat.lat], zoom: start?.zoom ?? KOMUNA_ZOOM }
    let map
    try {
      map = new maplibregl.Map({
        container: container.current,
        style: basemapStyle(latest.current.theme),
        ...view,
        minZoom: 10.5,
        maxZoom: 18,
        maxBounds: bounds([west - 0.045, south - 0.035, east + 0.045, north + 0.035]),
        attributionControl: { compact: false },
        interactive,
        dragRotate: false,
        pitchWithRotate: false,
        touchPitch: false,
        fadeDuration: 0,
      })
    } catch {
      status('webgl')
      return undefined
    }
    status('loading')
    // the first load: the style, the basemap's tiles and glyphs (MapLibre's worker parses them).
    // A basemap that fails, or a load that never ends, is reported instead of a blank map.
    let settled = false
    const settle = (value) => {
      if (settled) return
      settled = true
      clearTimeout(loadTimer)
      map.getContainer().dataset.status = value
      status(value)
    }
    const loadTimer = setTimeout(() => settle('timeout'), MAP_TIMEOUT)
    map.once('load', () => settle('ready'))
    map.on('error', (event) => {
      // only while starting: a live map keeps using its protocol
      if (event.sourceId !== BASEMAP || settled) return
      resetProtocol()
      settle('tiles')
    })
    // for the browser tests: the map object and the time it last finished drawing
    container.current.harta = map
    map.on('idle', () => {
      map.getContainer().dataset.idle = String(Date.now())
    })
    if (latest.current.padding) map.setPadding(latest.current.padding)
    addKomuna(map, seat)
    if (komunaButton) {
      const text = label?.('komuna.center') ?? seat.emri
      map.addControl(komunaControl(text, () => map.flyTo({ center: [seat.lng, seat.lat], zoom: KOMUNA_ZOOM, essential: true })), 'top-right')
    }
    map.touchZoomRotate.disableRotation()
    map.keyboard.disableRotation?.()
    mapRef.current = map
    const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 18, className: 'harta-tooltip', maxWidth: '260px' })
    let hoveredVillage = null
    let viewTimer = null

    const refresh = () => {
      const state = latest.current
      map.getSource('rastet')?.setData(caseFeatures(state.cases ?? []))
      map.getSource('rastet-grumbuj')?.setData(caseFeatures(state.cases ?? []))
      map.getSource('fshatrat')?.setData(villageFeatures(places, state.villages))
      setMode(map, state.mode)
      const filter = ['==', ['get', 'id'], state.selectedId ?? -1]
      map.setFilter('rastet-zgjedhur', filter)
      map.setFilter('rastet-unaza', filter)
    }

    const onStyle = async () => {
      if (!map.getSource('maska')) addOverlays(map, latest.current.theme, places)
      await addMarkerImages(map)
      ready.current = true
      setLoaded(true)
      refresh()
      map.getContainer().dataset.ready = 'true'
    }
    map.on('style.load', onStyle)

    const report = () => {
      clearTimeout(viewTimer)
      viewTimer = setTimeout(() => latest.current.onView?.(map.getBounds().toArray()), 200)
    }
    map.on('moveend', report)
    map.once('load', report)

    // clusters: HTML markers with the status mix ring (MapLibre clusters the source itself)
    const updateClusters = () => {
      const markers = clusterMarkers.current
      const keep = new Set()
      if (latest.current.mode === 'grumbuj' && map.getSource('rastet-grumbuj') && map.isSourceLoaded('rastet-grumbuj')) {
        for (const feature of map.querySourceFeatures('rastet-grumbuj')) {
          const p = feature.properties
          if (!p.cluster) continue
          const id = p.cluster_id
          if (keep.has(id)) continue
          keep.add(id)
          if (markers.has(id)) continue
          const { size, svg } = clusterSvg(p, p.point_count)
          const element = document.createElement('button')
          element.type = 'button'
          element.className = 'harta-grumbull'
          element.style.width = `${size}px`
          element.style.height = `${size}px`
          element.dataset.testid = 'cluster'
          element.dataset.count = p.point_count
          element.setAttribute('aria-label', label?.('cluster', { count: p.point_count }) ?? String(p.point_count))
          element.innerHTML = `${svg}<span>${Number(p.point_count)}</span>`
          element.addEventListener('click', async (event) => {
            event.stopPropagation()
            const zoom = await map.getSource('rastet-grumbuj').getClusterExpansionZoom(id)
            map.easeTo({ center: feature.geometry.coordinates, zoom: Math.min(zoom + 0.2, 18) })
          })
          markers.set(id, new maplibregl.Marker({ element }).setLngLat(feature.geometry.coordinates).addTo(map))
        }
      }
      for (const [id, marker] of markers) {
        if (!keep.has(id)) {
          marker.remove()
          markers.delete(id)
        }
      }
    }
    map.on('render', updateClusters)

    // hover tooltips
    const showCase = (event) => {
      const feature = event.features?.[0]
      if (!feature || latest.current.placing) return
      const item = latest.current.cases?.find((c) => c.id === feature.properties.id)
      if (!item) return
      map.getCanvas().style.cursor = 'pointer'
      popup.setLngLat(feature.geometry.coordinates).setDOMContent(tooltipNode(latest.current.describe(item))).addTo(map)
    }
    const hide = () => {
      map.getCanvas().style.cursor = latest.current.placing ? 'crosshair' : ''
      popup.remove()
    }
    for (const id of POINT_LAYERS) {
      map.on('mousemove', id, showCase)
      map.on('mouseleave', id, hide)
      map.on('click', id, (event) => {
        if (latest.current.placing) return
        event.preventDefault()
        latest.current.onSelect?.(event.features[0].properties.id)
      })
    }
    map.on('mousemove', 'fshatrat-fill', (event) => {
      const feature = event.features?.[0]
      if (!feature || latest.current.mode !== 'fshatrat') return
      if (hoveredVillage !== null) map.setFeatureState({ source: 'fshatrat', id: hoveredVillage }, { hover: false })
      hoveredVillage = feature.id
      map.setFeatureState({ source: 'fshatrat', id: hoveredVillage }, { hover: true })
      map.getCanvas().style.cursor = 'pointer'
      popup.setLngLat(event.lngLat).setDOMContent(tooltipNode(latest.current.describeVillage(feature.properties.emri, feature.properties.llogaritur))).addTo(map)
    })
    map.on('mouseleave', 'fshatrat-fill', () => {
      if (hoveredVillage !== null) map.setFeatureState({ source: 'fshatrat', id: hoveredVillage }, { hover: false })
      hoveredVillage = null
      hide()
    })
    map.on('click', 'fshatrat-fill', (event) => {
      if (latest.current.mode !== 'fshatrat' || event.defaultPrevented) return
      const name = event.features[0].properties.emri
      const village = places.fshatrat.features.find((f) => f.properties.emri === name)
      latest.current.onVillage?.(name)
      if (village) {
        const coordinates = polygonsOf(village.geometry).flatMap((polygon) => polygon[0])
        const xs = coordinates.map((p) => p[0])
        const ys = coordinates.map((p) => p[1])
        map.fitBounds([[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]], { padding: 60, maxZoom: 15.5 })
      }
    })
    map.on('click', (event) => {
      if (latest.current.placing) {
        latest.current.onPlace?.(event.lngLat)
        return
      }
      if (event.defaultPrevented) return
      const hit = map.queryRenderedFeatures(event.point, { layers: POINT_LAYERS.filter((id) => map.getLayer(id)) })
      if (hit.length === 0) latest.current.onSelect?.(null)
    })

    map.refresh = refresh
    const markers = clusterMarkers.current
    return () => {
      clearTimeout(viewTimer)
      clearTimeout(loadTimer)
      for (const marker of markers.values()) marker.remove()
      markers.clear()
      ready.current = false
      map.remove()
      mapRef.current = null
    }
    // the map is built once per places; later prop changes go through refresh()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [places])

  // data, layer, selection → the sources and filters
  useEffect(() => {
    const map = mapRef.current
    if (map && ready.current) {
      map.refresh()
      if (mode !== 'grumbuj') {
        for (const marker of clusterMarkers.current.values()) marker.remove()
        clusterMarkers.current.clear()
      }
      map.triggerRepaint()
    }
  }, [cases, mode, selectedId, villages])

  // light / dark: a new basemap; the overlays are added again on style.load
  const shownTheme = useRef(theme)
  useEffect(() => {
    const map = mapRef.current
    if (!map || shownTheme.current === theme) return
    shownTheme.current = theme
    ready.current = false
    map.setStyle(basemapStyle(theme), { diff: false })
  }, [theme])

  useEffect(() => {
    const map = mapRef.current
    if (map) map.getCanvas().style.cursor = placing ? 'crosshair' : ''
  }, [placing])

  // the pin: created once, then only moved (dragging it must not rebuild it)
  const pinLng = pin?.lng
  const pinLat = pin?.lat
  useEffect(() => {
    const map = mapRef.current
    if (!map || !loaded) return
    if (pinLng == null || pinLat == null) {
      pinMarker.current?.remove()
      pinMarker.current = null
      return
    }
    if (!pinMarker.current) {
      const element = pinElement(pinDraggable, label?.('pin.label'))
      const marker = new maplibregl.Marker({ element, anchor: 'bottom', draggable: pinDraggable })
      marker.on('drag', () => latest.current.onPin?.(marker.getLngLat(), true))
      marker.on('dragend', () => latest.current.onPin?.(marker.getLngLat(), false))
      if (pinDraggable) {
        // the keyboard moves the pin too: about 10 m a press, 50 m with Shift
        element.addEventListener('keydown', (event) => {
          const step = ARROWS[event.key]
          if (!step) return
          event.preventDefault()
          const metres = event.shiftKey ? 50 : 10
          const at = marker.getLngLat()
          const lat = at.lat + (step[1] * metres) / 111320
          const lng = at.lng + (step[0] * metres) / (111320 * Math.cos((at.lat * Math.PI) / 180))
          marker.setLngLat([lng, lat])
          latest.current.onPin?.(marker.getLngLat(), false)
        })
      }
      pinMarker.current = marker.setLngLat([pinLng, pinLat]).addTo(map)
    } else {
      pinMarker.current.setLngLat([pinLng, pinLat])
    }
  }, [pinLng, pinLat, pinDraggable, label, loaded])
  useEffect(() => () => {
    pinMarker.current?.remove()
    pinMarker.current = null
  }, [])

  // the panels over the map moved (filters folded / opened): keep the same place in the clear part
  const paddingKey = JSON.stringify(padding ?? null)
  useEffect(() => {
    const map = mapRef.current
    if (map && padding) map.easeTo({ padding, duration: 250 })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [paddingKey])

  useImperativeHandle(ref, () => ({
    map: () => mapRef.current,
    /** `exact`: exactly this zoom (a searched village or street), else at least this zoom (a case). */
    flyTo(item, zoom = FOCUS_ZOOM, exact = false) {
      const map = mapRef.current
      map?.flyTo({ center: [item.lng, item.lat], zoom: exact ? zoom : Math.max(map.getZoom(), zoom), essential: true })
    },
    /** STEP 39: every one of these cases in view (the results of a search). */
    fit(items) {
      const map = mapRef.current
      if (!map || !items?.length) return
      if (items.length === 1) {
        map.flyTo({ center: [items[0].lng, items[0].lat], zoom: Math.max(map.getZoom(), FOCUS_ZOOM - 1), essential: true })
        return
      }
      const xs = items.map((c) => c.lng)
      const ys = items.map((c) => c.lat)
      map.fitBounds([[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]], { padding: 60, maxZoom: FOCUS_ZOOM, essential: true })
    },
    /** The middle of the visible map (where a new pin starts). */
    centre() {
      const at = mapRef.current?.getCenter()
      return at ? { lng: at.lng, lat: at.lat } : null
    },
    /** "Qendro te Komuna": back to the municipality building at the town's zoom. */
    home() {
      const seat = komuna(places)
      mapRef.current?.flyTo({ center: [seat.lng, seat.lat], zoom: KOMUNA_ZOOM, essential: true })
    },
    zoomIn: () => mapRef.current?.zoomIn(),
    zoomOut: () => mapRef.current?.zoomOut(),
    /** The current view as a PNG data URL (read right after a fresh frame is drawn). */
    capture() {
      const map = mapRef.current
      return new Promise((resolve) => {
        map.once('render', () => resolve(map.getCanvas().toDataURL('image/png')))
        map.triggerRepaint()
      })
    },
  }), [places])

  return <div ref={container} className={`h-full w-full ${className}`} data-testid="map" role="region" aria-label={label?.('region')} />
}
