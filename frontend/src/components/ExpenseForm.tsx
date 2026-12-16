import { useRef, useState, type FormEvent } from 'react'
import { ApiError, createExpense, suggestCategory } from '../services/api'
import { categories, type Category, type Expense } from '../types'
import { currentAppDate } from '../utils'

export function ExpenseForm({ timezone, onSaved }: { timezone: string; onSaved: (expense: Expense) => void }) {
  const today = currentAppDate(timezone)
  const [description, setDescription] = useState('')
  const [amount, setAmount] = useState('')
  const [expenseDate, setExpenseDate] = useState(today)
  const [category, setCategory] = useState<Category>('Other')
  const [suggested, setSuggested] = useState<Category | null>(null)
  const [suggesting, setSuggesting] = useState(false)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState<{ text: string; kind: 'error' | 'success' } | null>(null)
  const idempotency = useRef<{ body: string; key: string } | null>(null)
  const submitting = useRef(false)

  async function getSuggestion() {
    if (!description.trim()) {
      setMessage({ text: 'Add a description first so I can suggest a category.', kind: 'error' })
      return
    }
    setSuggesting(true)
    setSuggested(null)
    setMessage(null)
    try {
      const result = await suggestCategory(description.trim())
      setSuggested(result.category)
    } catch (error) {
      const reason = error instanceof ApiError ? error.message : 'Could not get a suggestion.'
      setMessage({ text: `${reason} You can still save an expense with your own category.`, kind: 'error' })
    } finally {
      setSuggesting(false)
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting.current || suggesting) return
    submitting.current = true
    setSaving(true)
    setMessage(null)
    const input = { description: description.trim(), amount, expense_date: expenseDate, category }
    const body = JSON.stringify(input)
    try {
      if (!idempotency.current || idempotency.current.body !== body) {
        idempotency.current = { body, key: crypto.randomUUID() }
      }
      const expense = await createExpense(input, idempotency.current.key)
      onSaved(expense)
      idempotency.current = null
      setDescription('')
      setAmount('')
      setCategory('Other')
      setSuggested(null)
      setMessage({ text: 'Expense saved to your transactions.', kind: 'success' })
    } catch (error) {
      setMessage({ text: error instanceof Error ? error.message : 'Could not save this expense. Please try again.', kind: 'error' })
    } finally {
      submitting.current = false
      setSaving(false)
    }
  }

  return (
    <form className="expense-form" aria-label="Add an expense" onSubmit={save}>
      <div className="form-grid">
        <label className="field-label field-wide">Description
          <input value={description} onChange={(event) => { setDescription(event.target.value); setSuggested(null) }} placeholder="What did you spend on?" required maxLength={240} disabled={saving || suggesting} />
        </label>
        <label className="field-label">Amount
          <div className="amount-input"><span>₹</span><input aria-label="Amount in Indian rupees" type="number" inputMode="decimal" min="0.01" max="1000000000" step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} placeholder="0.00" required disabled={saving} /></div>
        </label>
        <label className="field-label">Date
          <input aria-label="Expense date" type="date" max={today} value={expenseDate} onChange={(event) => setExpenseDate(event.target.value)} required disabled={saving} />
        </label>
        <label className="field-label field-wide">Category
          <select value={category} onChange={(event) => setCategory(event.target.value as Category)} disabled={saving}>
            {categories.map((item) => <option key={item}>{item}</option>)}
          </select>
        </label>
      </div>
      <div className="suggestion-line">
        <button type="button" className="button button-soft button-suggest" onClick={() => void getSuggestion()} disabled={saving || suggesting || !description.trim()}>
          <span aria-hidden="true">✳</span>{suggesting ? 'Thinking…' : 'Suggest category'}
        </button>
        {suggested && <span className="suggestion-chip">Suggested: <strong>{suggested}</strong><button type="button" onClick={() => setCategory(suggested)} disabled={saving}>Use suggestion</button></span>}
      </div>
      <div className="form-footer">
        <div aria-live="polite" className={message ? `inline-message ${message.kind}` : 'inline-message'}>{message?.text}</div>
        <button type="submit" className="button button-primary" disabled={saving || suggesting}>{saving ? 'Saving…' : 'Save expense'}<span aria-hidden="true">↗</span></button>
      </div>
    </form>
  )
}
