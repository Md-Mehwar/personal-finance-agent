import { mkdtempSync } from 'node:fs'
import { randomUUID } from 'node:crypto'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { defineConfig, devices } from '@playwright/test'

const database = process.env.PFA_E2E_DATABASE_URL ?? `sqlite:///${join(mkdtempSync(join(tmpdir(), 'pfa-e2e-')), 'expenses.db')}`
const apiUrl = 'http://127.0.0.1:8011'
const baseURL = 'http://127.0.0.1:4179'
process.env.PFA_BROWSER_RUN_ID ??= randomUUID()

export default defineConfig({
  testDir: './e2e',
  workers: 1,
  timeout: 180_000,
  expect: { timeout: 15_000 },
  use: {
    ...devices['Desktop Chrome'],
    viewport: { width: 1440, height: 1050 },
    channel: process.env.PLAYWRIGHT_CHANNEL,
    actionTimeout: 15_000,
    baseURL,
    timezoneId: 'Asia/Kolkata',
    trace: 'retain-on-failure',
  },
  webServer: [
    {
      command: './.venv/bin/alembic upgrade head && ./.venv/bin/python -m tests.seed_agent_browser_accounts && ./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8011 --no-proxy-headers',
      cwd: fileURLToPath(new URL('../backend/', import.meta.url)),
      url: `${apiUrl}/api/health`,
      timeout: 120_000,
      stdout: 'pipe',
      env: {
        DATABASE_URL: database,
        APP_ENV: 'test',
        APP_TIMEZONE: 'Asia/Kolkata',
        COOKIE_SECURE: 'false',
        AI_PROVIDER: 'mock',
        OPENAI_API_KEY: '',
        OPENAI_MODEL: '',
        GEMINI_API_KEY: '',
        PFA_BROWSER_RUN_ID: process.env.PFA_BROWSER_RUN_ID,
      },
    },
    {
      command: 'npm run dev -- --port 4179 --strictPort --bypass-lock',
      url: baseURL,
      timeout: 120_000,
      stdout: 'pipe',
      env: { PFA_API_TARGET: apiUrl },
    },
  ],
})
