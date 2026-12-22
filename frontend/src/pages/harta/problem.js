/* Why a map did not load, so the page can say it clearly and offer "Provo përsëri" instead of
   spinning forever. Shared by the map page, the case mini-map and the citizen's picker. */

/** A map request (the places, the cases) that takes longer than this has failed. */
export const DATA_TIMEOUT = 20000
/** The map itself (the basemap tiles, the glyphs, MapLibre's worker) must have loaded by then. */
export const MAP_TIMEOUT = 25000

export const PROBLEMS = ['outdated', 'offline', 'timeout', 'load', 'tiles', 'webgl']

/**
 * What went wrong with a request to the API:
 * - 'outdated': a 404 without the app's error code is the web framework's own "Not Found": the
 *   backend does not have the route at all, i.e. it still runs older code (restart it);
 * - 'timeout': no answer within the request's timeout;
 * - 'offline': no answer at all (the backend is not running, or no network);
 * - 'load': any other failure (a server error).
 */
export function requestProblem(error) {
  const response = error?.response
  if (response?.status === 404 && !response.data?.code) return 'outdated'
  if (error?.code === 'ETIMEDOUT' || error?.code === 'ECONNABORTED') return 'timeout'
  if (!response) return 'offline'
  return 'load'
}

/** Whether the browser can draw the map (MapLibre needs WebGL). The test context is released
    at once (a browser allows only a few at a time). */
export function webglSupported(doc = globalThis.document) {
  try {
    const canvas = doc.createElement('canvas')
    const context = canvas.getContext('webgl2') || canvas.getContext('webgl')
    if (!context) return false
    context.getExtension?.('WEBGL_lose_context')?.loseContext()
    return true
  } catch {
    return false
  }
}

/** MapLibre's worker pool lives as long as the page: a map that timed out (its worker never
    started) can only be tried again by loading the page again. */
export function needsReload(problem) {
  return problem === 'timeout'
}

/** The first problem of the page: the data before the map (a map without data is no use). */
export function firstProblem(...problems) {
  return problems.find((problem) => PROBLEMS.includes(problem)) ?? null
}
