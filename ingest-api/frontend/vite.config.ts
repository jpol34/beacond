import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // Proxy API calls to the dockerized backend (`docker compose up`) so
    // frontend changes hot-reload via `npm run dev` without rebuilding the
    // Docker image. In production the frontend is served from the same
    // origin as the API, so no proxy/CORS setup is needed there.
    proxy: {
      '/health': 'http://localhost:8000',
      '/events': 'http://localhost:8000',
      '/sightings': 'http://localhost:8000',
      '/stats': 'http://localhost:8000',
      '/ui': 'http://localhost:8000',
    },
  },
})
