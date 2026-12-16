import { useRef, useState, type FormEvent } from 'react'
import { Download, Plus, Search } from 'lucide-react'
import { ExpenseForm } from '../components/ExpenseForm'
import { Confirm, Dialog, PageHeader, Status, useAction } from '../components/UI'
import { apiRequest, downloadFile } from '../services/api'
import { queryString, useResource } from '../services/resource'
import { categories } from '../types'
import { incomeCategories, type Kind, type LedgerPage, type Transaction } from '../types-finance'
import { currentAppDate, dateLabel, formatMoney } from '../utils'

const emptyFilters = { search: '', kind: '', category: '', start: '', end: '', minimum: '', maximum: '', sort: 'newest' }
const endpoint = (kind: Kind) => kind === 'income' ? '/income' : '/expenses'

export function TransactionTable({ rows, onEdit, onDelete }: { rows: Transaction[]; onEdit?: (row: Transaction) => void; onDelete?: (row: Transaction) => void }) {
  return rows.length ? <div className="table-scroll"><table>
    <thead><tr><th>Description</th><th>Type</th><th>Category</th><th>Date</th><th className="numeric">Amount</th>{onEdit && <th>Actions</th>}</tr></thead>
    <tbody>{rows.map((row) => <tr key={`${row.kind}-${row.id}`}><td><strong>{row.description}</strong>{row.notes && <small className="table-note">{row.notes}</small>}</td>
      <td><span className={`badge ${row.kind}`}>{row.kind === 'income' ? 'Income' : 'Expense'}</span></td><td>{row.category}</td><td>{dateLabel(row.date)}</td>
      <td className={`numeric ${row.kind}`}>{row.kind === 'income' ? '+' : '−'}{formatMoney(row.amount_paise)}</td>
      {onEdit && <td><div className="actions"><button type="button" className="text-button" onClick={() => onEdit(row)}>Edit</button>
        <button type="button" className="text-button expense" onClick={() => onDelete?.(row)}>Delete</button></div></td>}
    </tr>)}</tbody>
  </table></div> : <p className="empty-state">No transactions found.</p>
}

function EditTransaction({ kind, row, timezone, saved }: { kind: Kind; row: Transaction | undefined; timezone: string; saved: () => void }) {
  const action = useAction()
  const request = useRef<{ body: string; key: string } | undefined>(undefined)
  const dateKey = kind === 'income' ? 'income_date' : 'expense_date'
  const today = currentAppDate(timezone)

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    const body = JSON.stringify(fields)
    if (request.current?.body !== body) request.current = { body, key: crypto.randomUUID() }
    const url = endpoint(kind) + (row ? `/${row.id}` : '')
    void action.run(async () => {
      await apiRequest(url, { method: row ? 'PUT' : 'POST', body, headers: { 'Idempotency-Key': request.current!.key } })
      saved()
    })
  }

  return <form className="form-grid" onSubmit={submit}>
    <label className="field-label field-wide">Description<input name="description" defaultValue={row?.description} required maxLength={240} /></label>
    <label className="field-label">Amount in Indian rupees<input name="amount" type="number" inputMode="decimal" step="0.01" min="0.01" max="1000000000" defaultValue={row ? (row.amount_paise / 100).toFixed(2) : ''} required /></label>
    <label className="field-label">Date<input name={dateKey} type="date" max={today} defaultValue={row?.date ?? today} required /></label>
    <label className="field-label field-wide">Category<select name="category" defaultValue={row?.category ?? (kind === 'income' ? 'Salary' : 'Other')}>{(kind === 'income' ? incomeCategories : categories).map((category) => <option key={category}>{category}</option>)}</select></label>
    {kind === 'income' && <label className="field-label field-wide">Notes <span className="muted">(optional)</span><textarea name="notes" defaultValue={row?.notes ?? ''} maxLength={1000} rows={3} /></label>}
    <div className="field-wide dialog-actions"><Status error={action.error} /><button type="submit" className="button button-primary" disabled={action.busy}>{row ? 'Save changes' : 'Save income'}</button></div>
  </form>
}

export function Transactions({ timezone, incomeOnly = false }: { timezone: string; incomeOnly?: boolean }) {
  const [filters, setFilters] = useState(emptyFilters)
  const [page, setPage] = useState(1)
  const [form, setForm] = useState<{ kind: Kind; row?: Transaction }>()
  const [removing, setRemoving] = useState<Transaction>()
  const downloads = useAction()
  const [notice, setNotice] = useState('')
  const resource = useResource<LedgerPage>(`${incomeOnly ? '/income' : '/transactions'}?${queryString({ ...filters, page })}`)
  const selectedCategories = incomeOnly || filters.kind === 'income' ? incomeCategories : filters.kind === 'expense' ? categories : [...new Set([...categories, ...incomeCategories])]
  const pages = resource.data ? Math.max(1, Math.ceil(resource.data.total / resource.data.page_size)) : 1
  function filter(name: keyof typeof emptyFilters, value: string) {
    setPage(1)
    setFilters((existing) => ({ ...existing, [name]: value, ...(name === 'kind' ? { category: '' } : {}) }))
  }
  function saved() {
    setForm(undefined)
    setNotice('Transaction saved.')
    resource.refresh()
  }
  return <>
    <PageHeader title={incomeOnly ? 'Income' : 'Transactions'} detail={incomeOnly ? 'Record and review money coming in.' : 'Search, filter, and manage all your income and expenses.'}
      actions={<>{!incomeOnly && <button className="button button-soft" onClick={() => setForm({ kind: 'expense' })}><Plus size={16} /> Add expense</button>}
      <button className="button button-primary" onClick={() => setForm({ kind: 'income' })}><Plus size={16} /> Add income</button></>} />
    <section className="card">
      <div className="filter-grid">
        <label className="field-label search-field">Search description<div className="input-icon"><Search size={16} /><input value={filters.search} maxLength={240} onChange={(e) => filter('search', e.target.value)} placeholder="Search transactions" /></div></label>
        {!incomeOnly && <label className="field-label">Type<select value={filters.kind} onChange={(e) => filter('kind', e.target.value)}><option value="">All types</option><option value="expense">Expense</option><option value="income">Income</option></select></label>}
        <label className="field-label">Category<select value={filters.category} onChange={(e) => filter('category', e.target.value)}><option value="">All categories</option>{selectedCategories.map((item) => <option key={item}>{item}</option>)}</select></label>
        <label className="field-label">Sort<select value={filters.sort} onChange={(e) => filter('sort', e.target.value)}><option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="highest">Highest amount</option><option value="lowest">Lowest amount</option></select></label>
        {(['start', 'end', 'minimum', 'maximum'] as const).map((name) => <label key={name} className="field-label">{{ start: 'From date', end: 'To date', minimum: 'Minimum amount', maximum: 'Maximum amount' }[name]}
          <input type={name === 'start' || name === 'end' ? 'date' : 'number'} min={name === 'minimum' || name === 'maximum' ? '0' : undefined} step="0.01" value={filters[name]} onChange={(e) => filter(name, e.target.value)} /></label>)}
      </div>
      <div className="actions filter-actions"><button className="button button-soft" disabled={downloads.busy} onClick={() => void downloads.run(() => downloadFile(`/transactions/export?${queryString({ ...filters, kind: incomeOnly ? 'income' : filters.kind })}`, 'filtered-transactions.csv'))}><Download size={16} /> Export filtered CSV</button><button className="button button-soft" onClick={() => { setFilters(emptyFilters); setPage(1) }}>Clear filters</button></div>
      {notice && <p role="status" className="success">{notice}</p>}
      <Status loading={resource.loading} error={resource.error ?? downloads.error} />
      {resource.data && <><TransactionTable rows={resource.data.items} onEdit={(row) => setForm({ kind: row.kind, row })} onDelete={setRemoving} />
        <div className="pagination"><span>{resource.data.total} results · Page {page} of {pages}</span><span className="actions">
          <button className="button button-soft" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
          <button className="button button-soft" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
        </span></div></>}
    </section>
    {form && <Dialog title={form.row ? `Edit ${form.kind}` : `Add ${form.kind}`} onClose={() => setForm(undefined)}>
      {!form.row && form.kind === 'expense' ? <ExpenseForm timezone={timezone} onSaved={saved} /> : <EditTransaction kind={form.kind} row={form.row} timezone={timezone} saved={saved} />}
    </Dialog>}
    {removing && <Confirm title="Delete transaction?" detail={`Delete “${removing.description}”? This updates your financial totals.`} onClose={() => setRemoving(undefined)} action={async () => {
      await apiRequest(`${endpoint(removing.kind)}/${removing.id}`, { method: 'DELETE' })
      setRemoving(undefined)
      setNotice('Transaction deleted.')
      if (resource.data?.items.length === 1 && page > 1) setPage(page - 1)
      resource.refresh()
    }} />}
  </>
}
