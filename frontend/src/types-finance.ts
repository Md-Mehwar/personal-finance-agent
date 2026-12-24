export const incomeCategories = ['Salary', 'Freelance', 'Business', 'Scholarship', 'Investment Income', 'Gifts', 'Other'] as const

export type Kind = 'income' | 'expense'
export type Transaction = { id: string; kind: Kind; description: string; amount_paise: number; date: string; category: string; notes: string | null }
export type LedgerPage = { items: Transaction[]; total: number; page: number; page_size: number }
export type Budget = {
  id: string; month: string; category: string; amount_paise: number; spent_paise: number;
  remaining_paise: number; exceeded_paise: number; used_percent: number; status: 'normal' | 'approaching' | 'reached' | 'exceeded'
}

export type Totals = { income_paise: number; expense_paise: number; net_savings_paise: number; savings_rate: number | null; transaction_count: number }
export type Daily = { date: string; income_paise: number; expense_paise: number }
export type MonthTotal = Totals & { month: string }
export type Summary = Totals & { start: string; end: string; category_totals: Record<string, number>; daily: Daily[]; highest_spending_day: Daily | null; average_daily_paise: number }
export type Comparison = { current_month: string; previous_month: string | null; matched_days: boolean; current: Totals; previous: Totals | null; current_categories: Record<string, number>; previous_categories: Record<string, number>; expense_change_percent: number | null; income_change_percent: number | null }
export type Goal = { id: string; name: string; target_date: string; description: string | null; target_paise: number; initial_paise: number; saved_paise: number; remaining_paise: number; progress_percent: number; days_remaining: number; suggested_monthly_paise: number | null; completed: boolean; manually_completed: boolean; expired: boolean }
export type Contribution = { id: string; amount_paise: number; date: string; notes: string | null }
export type Schedule = { id: string; description: string; kind: Kind; amount_paise: number; category: string; frequency: string; start_date: string; end_date: string | null; next_due_date: string | null; active: boolean; status: 'paused' | 'overdue' | 'due' | 'upcoming' | 'ended' }
export type Overview = { month: string; summary: Summary; comparison: Comparison; trend: MonthTotal[]; budgets: Budget[]; recent: Transaction[]; largest_expenses: Transaction[]; upcoming: Schedule[]; goals: Goal[] }
export type Analytics = { summary: Summary; comparison: Comparison; trend: MonthTotal[]; largest_transactions: Transaction[]; insights: string[] }

export type Preferences = { dashboard_period: 'current' | 'previous'; budget_notifications: boolean; recurring_notifications: boolean; goal_notifications: boolean }
export type AccountSettings = { profile: import('./types').User; currency: 'INR'; timezone: string; preferences: Preferences; sample_available: boolean }
export type Notices = { unread: number; items: Array<{ id: string; message: string; destination: string; created_at: string; read_at: string | null }> }
export type CsvPreview = { batch_id: string | null; ready_count: number; invalid_count: number; duplicate_count: number; rows: Array<{ line: number; transaction: Transaction | null; issue: string | null; duplicate: boolean }> }
