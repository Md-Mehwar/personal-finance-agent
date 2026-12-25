import type { Category, ChatResponse, Expense, MonthlyStats, User } from '../types'

export class ApiError extends Error {
  status: number
  code?: string

  constructor(message: string, status: number, code?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

let csrfToken = ''
type Bootstrap = { timezone: string; portfolio_demo: boolean; simulated_ai: boolean }
let csrfRequest: Promise<Bootstrap> | undefined

async function requestApi(path: string, init: RequestInit = {}) {
  try {
    return await fetch('/api' + path, {
      ...init, credentials: 'same-origin', cache: 'no-store', redirect: 'error',
      signal: init.signal ?? AbortSignal.timeout(95_000),
    })
  } catch (failure) {
    if (init.signal?.aborted) throw failure
    throw new ApiError('Could not reach the finance service. Check your connection and try again.', 503)
  }
}

export function bootstrapCsrf(): Promise<Bootstrap> {
  csrfRequest ??= requestApi('/auth/csrf').then(async (response) => {
    if (!response.ok) throw new ApiError('Could not connect to the finance service.', response.status)
    const result = (await response.json()) as Bootstrap & { csrf_token: string }
    csrfToken = result.csrf_token
    return { timezone: result.timezone, portfolio_demo: result.portfolio_demo, simulated_ai: result.simulated_ai }
  }).finally(() => { csrfRequest = undefined })
  return csrfRequest
}

export async function apiRequest<T>(path: string, init: RequestInit = {}, retryCsrf = true): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  if (init.method && init.method !== 'GET' && csrfToken) headers.set('X-CSRF-Token', csrfToken)
  const response = await requestApi(path, { ...init, headers })
  const result = response.status === 204 ? undefined : await response.json().catch(() => undefined)
  if (!response.ok) {
    const error = result?.error
    if (response.status === 403 && error?.code === 'csrf_failed' && retryCsrf) {
      await bootstrapCsrf()
      return apiRequest(path, init, false)
    }
    throw new ApiError(error?.message ?? 'Something went wrong. Please try again.', response.status, error?.code)
  }
  if (response.status !== 204 && result === undefined) throw new ApiError('The finance service returned an unreadable response.', 503)
  const rotatedToken = response.headers.get('X-CSRF-Token')
  if (rotatedToken) csrfToken = rotatedToken
  if (init.method && init.method !== 'GET' && /^\/(expenses(?!\/suggest-category)|income|budgets|goals|recurring|settings|transactions\/import\/[^/]+\/confirm)(?:\/|$)/.test(path)) {
    window.dispatchEvent(new Event('pfa:financial-change'))
  }
  return result as T
}

export function getMe(): Promise<User> {
  return apiRequest('/auth/me')
}

export function register(input: { name: string; email: string; password: string; demo_confirmed: boolean }): Promise<User> {
  return apiRequest('/auth/register', { method: 'POST', body: JSON.stringify(input) })
}

export function login(input: { email: string; password: string }): Promise<User> {
  return apiRequest('/auth/login', { method: 'POST', body: JSON.stringify(input) })
}

export async function logout(): Promise<void> {
  await apiRequest('/auth/logout', { method: 'POST' })
}

export function getExpenses(): Promise<{ items: Expense[] }> {
  return apiRequest('/expenses')
}

export function createExpense(
  input: { description: string; amount: string; expense_date: string; category: string },
  idempotencyKey: string,
): Promise<Expense> {
  return apiRequest('/expenses', {
    method: 'POST',
    headers: { 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify(input),
  })
}

export function suggestCategory(description: string): Promise<{ category: Category }> {
  return apiRequest('/expenses/suggest-category', { method: 'POST', body: JSON.stringify({ description }) })
}

export function getMonthlyStats(month: string): Promise<MonthlyStats> {
  return apiRequest(`/stats/monthly?month=${encodeURIComponent(month)}`)
}

export function askSpending(message: string, context?: string): Promise<ChatResponse> {
  return apiRequest('/chat', { method: 'POST', body: JSON.stringify({ message, context }) })
}

export async function downloadFile(path: string, filename: string) {
  const response = await requestApi(path)
  if (!response.ok) {
    const result = await response.json().catch(() => undefined)
    throw new ApiError(result?.error?.message ?? 'The download could not be prepared.', response.status)
  }
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.append(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
