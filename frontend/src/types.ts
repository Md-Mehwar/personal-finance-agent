export const categories = [
  'Food and Dining',
  'Groceries',
  'Transportation',
  'Shopping',
  'Entertainment',
  'Education',
  'Healthcare',
  'Bills and Utilities',
  'Travel',
  'Other',
] as const

export type Category = (typeof categories)[number]

export type User = {
  id: string
  name: string
  email: string
  created_at: string
}

export type Expense = {
  id: string
  description: string
  amount_paise: number
  expense_date: string
  category: Category
  created_at: string
}

export type MonthlyStats = {
  month: string
  total_paise: number
  expense_count: number
  category_totals: Partial<Record<Category, number>>
}

export type ChatResponse = {
  answer: string
  month: string | null
  clarification_needed: boolean
}
