import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

const apiPort = Number(process.env.DATALENS_API_PORT || 8000)
const proxy = { '/api': `http://127.0.0.1:${apiPort}` }

export default defineConfig({
  plugins: [vue()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy,
  },
  preview: {
    host: '127.0.0.1',
    port: 4173,
    strictPort: true,
    proxy,
  },
})
