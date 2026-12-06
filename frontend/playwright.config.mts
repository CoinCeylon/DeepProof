import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests/browser',

  testMatch: '**/*.spec.ts',

  fullyParallel: false,

  workers: 1,

  retries: 0,

  timeout: 30_000,

  reporter: 'list',

  outputDir: process.env.PLAYWRIGHT_OUTPUT_DIR || './test-results',

  use: {
    browserName: 'chromium',
    ...(process.env.PLAYWRIGHT_BROWSER_CHANNEL
      ? { channel: process.env.PLAYWRIGHT_BROWSER_CHANNEL }
      : {}),
    headless: true,

    baseURL: 'http://127.0.0.1:5174',

    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    video: 'off',
  },

  webServer: {
    command:
      'npm run dev -- --config vite.browser.config.mts',

    url:
      'http://127.0.0.1:5174/tests/browser/index.html',

    reuseExistingServer: false,

    timeout: 60_000,
  },
})
