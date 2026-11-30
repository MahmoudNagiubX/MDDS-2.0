import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { defineConfig } from '@playwright/test'

const frontendDir = path.dirname(fileURLToPath(import.meta.url))
const projectRoot = path.resolve(frontendDir, '..')
const python = path.join(projectRoot, '.venv-training', 'Scripts', 'python.exe')
const backendScript = path.join(projectRoot, 'scripts', 'phase09_browser_test_server.py')
const backendPort = process.env.MDDS_E2E_BACKEND_PORT || '5000'
const frontendPort = process.env.MDDS_E2E_FRONTEND_PORT || '5173'

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  timeout: 180_000,
  expect: { timeout: 45_000 },
  reporter: 'list',
  outputDir: './test-results',
  use: {
    baseURL: `http://127.0.0.1:${frontendPort}`,
    browserName: 'chromium',
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
  },
  webServer: [
    {
      command: `"${python}" "${backendScript}"`,
      cwd: projectRoot,
      url: `http://127.0.0.1:${backendPort}/api/health`,
      env: { ...process.env, MDDS_E2E_BACKEND_PORT: backendPort },
      timeout: 60_000,
      reuseExistingServer: false,
      stdout: 'pipe',
      stderr: 'pipe',
    },
    {
      command: `npm run dev -- --host 127.0.0.1 --port ${frontendPort} --bypass-lock`,
      cwd: frontendDir,
      url: `http://127.0.0.1:${frontendPort}/`,
      env: {
        ...process.env,
        MDDS_E2E_BACKEND_PORT: backendPort,
        MDDS_E2E_FRONTEND_PORT: frontendPort,
      },
      timeout: 30_000,
      reuseExistingServer: false,
      stdout: 'pipe',
      stderr: 'pipe',
    },
  ],
})
