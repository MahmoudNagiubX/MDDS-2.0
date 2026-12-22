import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ command }) => {
  const frontendPort = Number(process.env.MDDS_E2E_FRONTEND_PORT || 5173)
  const backendPort = process.env.MDDS_E2E_BACKEND_PORT || '5000'
  return {
    // Flask serves the production bundle beneath /app while legacy routes remain intact.
    base: command === 'build' ? '/app/' : '/',
    plugins: [react()],
    server: {
      host: '127.0.0.1',
      port: frontendPort,
      strictPort: true,
      proxy: {
        '/api': { target: `http://127.0.0.1:${backendPort}`, changeOrigin: false },
      },
    },
    build: {
      outDir: '../app/ui/react_dist',
      emptyOutDir: true,
      sourcemap: false,
    },
    test: {
      environment: 'jsdom',
      setupFiles: './src/testSetup.js',
      exclude: ['e2e/**', 'node_modules/**'],
      restoreMocks: true,
      clearMocks: true,
    },
  }
})
