import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ command }) => ({
  // Flask serves the production bundle beneath /app while legacy routes remain intact.
  base: command === 'build' ? '/app/' : '/',
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': { target: 'http://127.0.0.1:5000', changeOrigin: false },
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
}))
