export const incomeCategories = ['Salary', 'Freelance', 'Business', 'Scholarship', 'Investment Income', 'Gifts', 'Other'] as const

export type Kind = 'income' | 'expense'
export type Transaction = { id: string; kind: Kind; description: string; amount_paise: number; date: string; category: string; notes: string | null }
export type LedgerPage = { items: Transaction[]; total: number; page: number; page_size: number }
export type Budget = {
  id: string; month: string; category: string; amount_paise: number; spent_paise: number;
  remaining_paise: number; exceeded_paise: number; used_percent: number; status: 'normal' | 'approaching' | 'reached' | 'exceeded'
}
