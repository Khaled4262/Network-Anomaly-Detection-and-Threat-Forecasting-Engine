import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'
import { resolveApiBase } from './src/apiBase.js'

// The browser only talks to the page's own origin. In a deployment nginx passes
// /api on to the API (see nginx.conf); here Vite does it.
const proxy = {
  '/api': {
    target: 'http://127.0.0.1:8000',
    rewrite: (path) => path.replace(/^\/api/, ''),
  },
}

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  // Stops the build if the address isn't safe to publish.
  resolveApiBase(loadEnv(mode, import.meta.dirname).VITE_API_BASE_URL)
  return {
    plugins: [react()],
    server: { proxy },
    preview: { proxy },
  }
})
