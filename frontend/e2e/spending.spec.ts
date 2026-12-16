import { randomUUID } from 'node:crypto'
import { fileURLToPath } from 'node:url'
import { expect, test, type Locator, type Page } from '@playwright/test'

const password = 'playwright-demo-password'
const screenshotDir = fileURLToPath(new URL('../../docs/screenshots/', import.meta.url))

async function capture(target: Page | Locator, name: string) {
  if (process.env.PFA_CAPTURE_SCREENSHOTS === '1') {
    await target.screenshot({ path: `${screenshotDir}${name}.png`, animations: 'disabled', caret: 'hide' })
  }
}

async function register(page: Page, name: string, email: string) {
  await page.getByRole('button', { name: 'Create an account' }).click()
  await page.getByLabel('Full name').fill(name)
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await expect(page.getByRole('heading', { name: `Good to see you, ${name.split(' ')[0]}.` })).toBeVisible()
}

async function enterExpense(form: Locator, description: string, amount: string) {
  await form.getByLabel('Description').fill(description)
  await form.getByLabel('Amount in Indian rupees').fill(amount)
  await expect(form.getByLabel('Expense date')).not.toHaveValue('')
}

async function save(page: Page, form: Locator, description: string) {
  await form.getByRole('button', { name: 'Save expense' }).click()
  await expect(page.getByRole('region', { name: 'Recent transactions' }).getByRole('row').filter({ hasText: description })).toBeVisible()
}

test('registers, signs in, tracks spending, clarifies a question, and isolates accounts', async ({ page, browser, baseURL }) => {
  const browserErrors: string[] = []
  page.on('pageerror', (error) => browserErrors.push(error.message))
  const email = `aanya-${randomUUID()}@example.com`
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Sign in to your account' })).toBeVisible()
  await capture(page, '01-sign-in')
  await page.getByRole('button', { name: 'Create an account' }).click()
  await expect(page.getByRole('heading', { name: 'Create your account' })).toBeVisible()
  await capture(page, '02-registration')
  await page.getByLabel('Full name').fill('Aanya Mehta')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Good to see you, Aanya.' })).toBeVisible()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()

  const monthInput = page.getByLabel('Select month')
  const month = await monthInput.inputValue()
  const monthName = new Intl.DateTimeFormat('en-IN', { month: 'long', year: 'numeric', timeZone: 'UTC' })
    .format(new Date(`${month}-01T00:00:00Z`))
  const summary = page.getByRole('region', { name: `${monthName} summary` })
  const form = page.getByRole('form', { name: 'Add an expense' })

  await enterExpense(form, 'Lunch at restaurant', '125.50')
  await form.getByRole('button', { name: 'Suggest category' }).click()
  await expect(form.locator('.suggestion-chip')).toContainText('Food and Dining')
  await form.getByRole('button', { name: 'Use suggestion' }).click()
  await expect(form.getByLabel('Category')).toHaveValue('Food and Dining')
  await form.getByLabel('Category').selectOption('Groceries')
  await capture(form, '03-category-override')
  await save(page, form, 'Lunch at restaurant')
  await expect(page.getByRole('region', { name: 'Recent transactions' }).getByRole('row').filter({ hasText: 'Lunch at restaurant' })).toContainText('Groceries')

  await enterExpense(form, 'Metro pass', '240.00')
  await form.getByLabel('Category').selectOption('Transportation')
  await save(page, form, 'Metro pass')
  await enterExpense(form, 'Netflix subscription', '399.00')
  await form.getByLabel('Category').selectOption('Entertainment')
  await save(page, form, 'Netflix subscription')

  await page.reload()
  await expect(summary).toContainText('₹764.50')
  const dashboardTotal = (await summary.locator('.summary-primary > strong').innerText()).trim()
  await expect(page.getByRole('region', { name: 'Recent transactions' }).getByRole('row').filter({ hasText: 'Lunch at restaurant' })).toContainText('₹125.50')
  await expect(page.locator('.category-list')).toContainText('Transportation')
  await expect(page.locator('path.recharts-sector')).toHaveCount(3)
  await capture(page, '04-dashboard')
  await monthInput.fill('2000-01')
  await expect(page.getByRole('region', { name: 'January 2000 summary' })).toContainText('₹0.00')
  await expect(page.getByText('No spending recorded for this month')).toBeVisible()
  await monthInput.fill(month)
  await expect(summary).toContainText(dashboardTotal)

  await page.getByRole('link', { name: 'Ask My Spending' }).click()
  const assistant = page.getByRole('region', { name: 'Ask My Spending' })
  await assistant.getByRole('button', { name: 'How much did I spend this month?' }).click()
  await expect(assistant.locator('.assistant-response')).toContainText(`In ${monthName}, you spent ${dashboardTotal} across 3 expenses.`)
  await assistant.getByLabel('Ask a spending question').fill('How much did I spend last year?')
  await assistant.getByRole('button', { name: 'Ask', exact: true }).click()
  await expect(assistant.getByText('Which single month would you like me to check?')).toBeVisible()
  await assistant.getByLabel('Reply to the assistant').fill(monthName)
  await assistant.getByRole('button', { name: 'Ask', exact: true }).click()
  await expect(assistant.locator('.assistant-response').last()).toContainText(dashboardTotal)
  await capture(assistant, '05-spending-assistant')

  const other = await browser.newContext({ baseURL })
  try {
    const second = await other.newPage()
    await second.goto('/')
    await register(second, 'Rohan Shah', `rohan-${randomUUID()}@example.com`)
    await expect(second.getByRole('region', { name: `${monthName} summary` })).toContainText('₹0.00')
    const otherForm = second.getByRole('form', { name: 'Add an expense' })
    await enterExpense(otherForm, 'Design course', '89.20')
    await otherForm.getByLabel('Category').selectOption('Education')
    await save(second, otherForm, 'Design course')
    await expect(second.getByRole('region', { name: 'Recent transactions' }).getByRole('row').filter({ hasText: 'Lunch at restaurant' })).toHaveCount(0)
    await second.getByRole('link', { name: 'Ask My Spending' }).click()
    await second.getByRole('button', { name: 'How much did I spend this month?' }).click()
    await expect(second.locator('.assistant-response')).toContainText('₹89.20')
    await expect(second.locator('.assistant-response')).not.toContainText(dashboardTotal)
    await second.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Overview' }).click()
    await expect(second.getByRole('region', { name: `${monthName} summary` })).toContainText('₹89.20')
    await capture(second, '06-account-isolation')
    await expect(page.getByRole('region', { name: 'Recent transactions' }).getByRole('row').filter({ hasText: 'Design course' })).toHaveCount(0)
  } finally {
    await other.close()
  }

  await page.bringToFront()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Sign in to your account' })).toBeVisible()
  expect(browserErrors).toEqual([])
})

test('mobile layout keeps the expense workflow and transaction date available', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await register(page, 'Mobile Tester', `mobile-${randomUUID()}@example.com`)
  const form = page.getByRole('form', { name: 'Add an expense' })
  await enterExpense(form, 'Mobile purchase', '0.01')
  await save(page, form, 'Mobile purchase')
  await expect(page.getByRole('region', { name: 'Recent transactions' }).getByRole('columnheader', { name: 'Date' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Recent transactions' }).getByRole('row').filter({ hasText: 'Mobile purchase' })).toContainText('₹0.01')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
})
