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
let csrfRequest: Promise<string> | undefined

export function bootstrapCsrf(): Promise<string> {
  csrfRequest ??= fetch('/api/auth/csrf', { credentials: 'same-origin' }).then(async (response) => {
    if (!response.ok) throw new ApiError('Could not connect to the finance service.', response.status)
    const result = (await response.json()) as { csrf_token: string; timezone: string }
    csrfToken = result.csrf_token
    return result.timezone
  }).finally(() => { csrfRequest = undefined })
  return csrfRequest
}

async function request<T>(path: string, init: RequestInit = {}, retryCsrf = true): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  if (init.method && init.method !== 'GET' && csrfToken) headers.set('X-CSRF-Token', csrfToken)
  const response = await fetch(`/api${path}`, { ...init, headers, credentials: 'same-origin' })
  const result = response.status === 204 ? undefined : await response.json().catch(() => undefined)
  if (!response.ok) {
    const error = result?.error
    if (response.status === 403 && error?.code === 'csrf_failed' && retryCsrf) {
      await bootstrapCsrf()
      return request(path, init, false)
    }
    throw new ApiError(error?.message ?? 'Something went wrong. Please try again.', response.status, error?.code)
  }
  const rotatedToken = response.headers.get('X-CSRF-Token')
  if (rotatedToken) csrfToken = rotatedToken
  return result as T
}

export function getMe(): Promise<User> {
  return request('/auth/me')
}

export function register(input: { name: string; email: string; password: string }): Promise<User> {
  return request('/auth/register', { method: 'POST', body: JSON.stringify(input) })
}

export function login(input: { email: string; password: string }): Promise<User> {
  return request('/auth/login', { method: 'POST', body: JSON.stringify(input) })
}

export async function logout(): Promise<void> {
  await request('/auth/logout', { method: 'POST' })
}

export function getExpenses(): Promise<{ items: Expense[] }> {
  return request('/expenses')
}

export function createExpense(
  input: { description: string; amount: string; expense_date: string; category: string },
  idempotencyKey: string,
): Promise<Expense> {
  return request('/expenses', {
    method: 'POST',
    headers: { 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify(input),
  })
}

export function suggestCategory(description: string): Promise<{ category: Category }> {
  return request('/expenses/suggest-category', { method: 'POST', body: JSON.stringify({ description }) })
}

export function getMonthlyStats(month: string): Promise<MonthlyStats> {
  return request(`/stats/monthly?month=${encodeURIComponent(month)}`)
}

export function askSpending(message: string, context?: string): Promise<ChatResponse> {
  return request('/chat', { method: 'POST', body: JSON.stringify({ message, context }) })
}
