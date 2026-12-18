import { defineConfig } from 'vite'

// The warehouse app runs on old, slow phones: Preact instead of React, no UI library, and
// output that older Android browsers run (ES2017; modules need Chrome 61 / Safari 11).
// Local `npm run dev` proxies /api to the Docker backend; set VITE_API_PROXY for runserver.
// The production image serves it with nginx, which proxies same-origin /api.
const apiProxy = process.env.VITE_API_PROXY || 'http://127.0.0.1:8038'

export default defineConfig({
  esbuild: {
    jsx: 'automatic',
    jsxImportSource: 'preact',
  },
  build: {
    target: ['es2017', 'chrome61', 'safari11'],
    cssTarget: ['chrome61', 'safari11'],
  },
  server: {
    port: 5139,
    proxy: {
      '/api': {
        target: apiProxy,
        changeOrigin: true,
      },
    },
  },
})
