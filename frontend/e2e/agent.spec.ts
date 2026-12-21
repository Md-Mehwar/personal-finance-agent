import { fileURLToPath } from 'node:url'
import { expect, test, type Page } from '@playwright/test'

async function signIn(page: Page, label: 'batch' | 'context' | 'isolation' | 'cancel') {
  await page.goto('/')
  await page.getByLabel('Email address').fill('agent-' + label + '-' + process.env.PFA_BROWSER_RUN_ID + '@example.com')
  await page.getByLabel('Password').fill('playwright-agent-demo-password')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Good to see you, Assistant.' })).toBeVisible()
}

async function openAssistant(page: Page) {
  await page.getByRole('link', { name: 'Financial Assistant', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Financial assistant', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'New conversation', exact: true }).click()
}

async function write(page: Page, text: string) {
  await page.getByLabel('Message the financial assistant').fill(text)
  await page.getByRole('button', { name: /^(Send|Retry)$/ }).click()
}

async function capture(page: Page, name: string) {
  if (process.env.PFA_CAPTURE_AGENT_SCREENSHOTS !== '1') return
  const path = fileURLToPath(new URL('../../docs/screenshots/v3-' + name + '.png', import.meta.url))
  await page.screenshot({ path, animations: 'disabled', caret: 'hide' })
}

test('assistant proposes an atomic batch, preserves rejection, and updates the dashboard after approval', async ({ page }) => {
  await signIn(page, 'batch')
  await openAssistant(page)
  const question = 'I spent ₹350 on lunch and ₹120 on transport. Add both and tell me my remaining budget.'
  await write(page, question)
  const first = page.getByRole('region', { name: 'Financial decision' }).first()
  await expect(first).toContainText('Pending')
  await expect(first).toContainText('₹350.00')
  await expect(first).toContainText('₹120.00')
  await expect(first).toContainText('₹470.00')
  await page.getByText('Tool activity', { exact: true }).last().click()
  await expect(page.getByText('Preparing proposed changes', { exact: true })).toBeVisible()
  await capture(page, 'assistant-desktop')
  await first.getByRole('button', { name: 'Reject', exact: true }).click()
  await expect(first).toContainText('Proposal rejected.')
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Overview', exact: true }).click()
  await expect(page.getByRole('region', { name: /summary$/ })).toContainText('₹0.00')

  await page.getByRole('link', { name: 'Financial Assistant', exact: true }).click()
  await page.getByRole('navigation', { name: 'Saved conversations' }).getByRole('button', { name: 'New conversation' }).click()
  await expect(first).toContainText('Rejected')
  await write(page, question)
  const second = page.getByRole('region', { name: 'Financial decision' }).last()
  await second.getByRole('button', { name: 'Approve', exact: true }).click()
  await expect(second).toContainText('Approved changes were saved and verified.')
  await expect(second).toContainText('₹470.00')
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Overview', exact: true }).click()
  await expect(page.getByRole('region', { name: /summary$/ })).toContainText('₹470.00')
})

test('persistent context, safe report download and responsive light and dark themes', async ({ page, browser }) => {
  await signIn(page, 'context')
  await openAssistant(page)
  await write(page, 'How much did I spend in November 2024?')
  await expect(page.getByRole('heading', { name: 'Financial summary' })).toBeVisible()
  await write(page, 'Compare that with October 2024.')
  await expect(page.getByRole('heading', { name: 'Period comparison' })).toBeVisible()
  await expect(page.getByText('2024-11-01', { exact: true }).last()).toBeVisible()
  await write(page, 'Generate a financial report for the previous quarter.')
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download PDF' }).click()
  expect((await download).suggestedFilename()).toBe('financial-report.pdf')
  await page.getByRole('button', { name: 'Rename', exact: true }).click()
  await page.getByLabel('Title', { exact: true }).fill('Synthetic report')
  await page.getByRole('button', { name: 'Save title' }).click()
  await expect(page.getByRole('button', { name: 'Synthetic report' })).toBeVisible()

  const other = await browser.newPage()
  try {
    await signIn(other, 'isolation')
    await other.getByRole('link', { name: 'Financial Assistant', exact: true }).click()
    await expect(other.getByRole('button', { name: 'Synthetic report' })).toHaveCount(0)
  } finally { await other.close() }

  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.getByLabel('Theme', { exact: true }).selectOption('light')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(page.getByLabel('Message the financial assistant')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.getByLabel('Theme', { exact: true }).selectOption('dark')
  await capture(page, 'assistant-mobile')
})

test('assistant cancellation and provider errors leave a retryable draft', async ({ page }) => {
  await signIn(page, 'cancel')
  await openAssistant(page)
  let release: () => void = () => undefined
  const hold = new Promise<void>((resolve) => { release = resolve })
  await page.route('**/api/agent/conversations/*/messages', async (route) => {
    await hold
    await route.abort().catch(() => undefined)
  })
  const question = 'I spent ₹45 on groceries today.'
  await write(page, question)
  await expect(page.getByRole('button', { name: 'Cancel', exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Cancel', exact: true }).click()
  await expect(page.getByLabel('Message the financial assistant')).toHaveValue(question)
  release()
  await page.unroute('**/api/agent/conversations/*/messages')
  await expect(page.getByRole('region', { name: 'Financial decision' })).toHaveCount(0)

  await page.route('**/api/agent/conversations/*/messages', async (route) => {
    await route.fulfill({ status: 503, json: { error: { code: 'agent_unavailable', message: 'Synthetic provider failure.' } } })
  })
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('Synthetic provider failure.')
  await page.unroute('**/api/agent/conversations/*/messages')
  await page.getByRole('button', { name: 'Retry', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Financial decision' })).toContainText('₹45.00')
})
