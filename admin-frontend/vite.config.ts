import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Local `npm run dev` proxies /api to the Docker backend port.
// Set VITE_API_PROXY to point at `manage.py runserver` instead.
// The production image uses same-origin /api through nginx.
const apiProxy = process.env.VITE_API_PROXY || 'http://127.0.0.1:8038'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5138,
    proxy: {
      '/api': {
        target: apiProxy,
        changeOrigin: true,
      },
    },
  },
})
