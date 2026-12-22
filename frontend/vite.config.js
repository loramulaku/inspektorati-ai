import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  // the dev server answers this computer only, never the network (GHSA-p4f5-76q4-ffq7)
  server: { host: 'localhost' },
  preview: { host: 'localhost' },
  // the map's worker (STEP 32) is an ES module worker
  worker: { format: 'es' },
  // Vite 8 refuses a second dev server with the same cache (its "command lock"): the Selenium
  // tests' frontend (5180) gets its own, so the tests run while the everyday one (5173) is open
  cacheDir: process.env.VITE_CACHE_DIR || 'node_modules/.vite',
})
