import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  // the dev server answers this computer only, never the network (GHSA-p4f5-76q4-ffq7).
  // Always 5173 (STEP 36): if it is taken Vite stops with an error instead of moving to 5174, which the
  // backend (CORS, the chat's WebSocket) would not know. start.bat frees it first. The Selenium tests
  // pass their own --port.
  server: { host: 'localhost', port: 5173, strictPort: true },
  preview: { host: 'localhost' },
  // the map's worker (STEP 32) is an ES module worker
  worker: { format: 'es' },
  // Vite 8 refuses a second dev server with the same cache (its "command lock"): the Selenium
  // tests' frontend (5180) gets its own, so the tests run while the everyday one (5173) is open
  cacheDir: process.env.VITE_CACHE_DIR || 'node_modules/.vite',
})
