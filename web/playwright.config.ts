import { defineConfig, devices } from '@playwright/test'

const port = 18090
// A second server with a stand-in for the speech service.
export const SPEAKING = 'http://127.0.0.1:18091'
const chromium = process.env.E2E_CHROMIUM

export default defineConfig({
  testDir: 'e2e',
  // One server with one database: people in the tests must not share a session.
  workers: 1,
  forbidOnly: !!process.env.CI,
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    trace: 'retain-on-failure',
    // Safari's engine by default, because the app is made for the iPhone.
    ...devices['iPhone 15'],
    ...(chromium ? { defaultBrowserType: 'chromium', launchOptions: { executablePath: chromium } } : {}),
  },
  webServer: [`${port}`, '18091 speaking'].map((how) => ({
    command: `uv run python tests/demo.py ${how}`,
    cwd: '../server',
    url: `http://127.0.0.1:${how.split(' ')[0]}/health`,
    gracefulShutdown: { signal: 'SIGINT', timeout: 5000 },
  })),
})
