import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Proxy API calls to the FastAPI backend so the frontend stays on a single origin
    // and runs offline without CDN or cross-origin requests.
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
