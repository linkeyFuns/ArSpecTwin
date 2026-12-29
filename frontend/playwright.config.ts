import { defineConfig } from '@playwright/test'
import { fileURLToPath } from 'node:url'

const appUrl = `http://127.0.0.1:${process.env.ARSPECTWIN_E2E_PORT ?? '18893'}`

export default defineConfig({
  testDir: './e2e',
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 15_000 },
  use: {
    baseURL: appUrl,
    browserName: 'chromium',
    channel: process.env.ARSPECTWIN_E2E_BROWSER_CHANNEL,
  },
  webServer: {
    command: process.platform === 'win32'
      ? '.venv\\Scripts\\python.exe -m frontend.e2e.serve'
      : 'python -m frontend.e2e.serve',
    cwd: fileURLToPath(new URL('..', import.meta.url)),
    url: `${appUrl}/api/health`,
    reuseExistingServer: false,
    timeout: 60_000,
  },
})
