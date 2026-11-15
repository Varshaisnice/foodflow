import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// In development the React app talks to the API Gateway (docker compose) through this proxy.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { '/api': { target: process.env.VITE_GATEWAY_URL || 'http://localhost:8080', changeOrigin: true } },
  },
})
