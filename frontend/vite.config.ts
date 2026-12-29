import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The dev server and the API both stay on loopback. /api is proxied so the browser sees one origin.
export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
})
