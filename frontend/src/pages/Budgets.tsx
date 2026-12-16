import { useState, type FormEvent } from 'react'
import { Plus } from 'lucide-react'
import { Card, Confirm, Dialog, MonthSelect, PageHeader, Status, useAction } from '../components/UI'
import { apiRequest } from '../services/api'
import { useResource } from '../services/resource'
import { categories } from '../types'
import type { Budget } from '../types-finance'
import { currentAppDate, formatMoney } from '../utils'

export const budgetLabels = { normal: 'Normal', approaching: 'Approaching limit', reached: 'Limit reached', exceeded: 'Budget exceeded' }

export function BudgetUsage({ budget }: { budget: Budget }) {
  return <>
    <div className="metric-row"><span>Spent <strong>{formatMoney(budget.spent_paise)}</strong></span><span>Allocated <strong>{formatMoney(budget.amount_paise)}</strong></span></div>
    <progress className={budget.status} aria-label={`${budget.category} budget used`} max={100} value={Math.min(budget.used_percent, 100)} />
    <div className="metric-row"><span>{budget.used_percent}% used · {budgetLabels[budget.status]}</span>
      <strong>{budget.exceeded_paise ? `${formatMoney(budget.exceeded_paise)} over` : `${formatMoney(budget.remaining_paise)} remaining`}</strong></div>
  </>
}

function BudgetForm({ month, edit, saved }: { month: string; edit?: Budget; saved: (month: string) => void }) {
  const action = useAction()
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const body = Object.fromEntries(new FormData(event.currentTarget))
    void action.run(async () => {
      await apiRequest(edit ? `/budgets/${edit.id}` : '/budgets', { method: edit ? 'PUT' : 'POST', body: JSON.stringify(body) })
      saved(String(body.month))
    })
  }
  return <form className="form-grid" onSubmit={submit}>
    <label className="field-label">Budget month<input name="month" type="month" required defaultValue={edit?.month ?? month} /></label>
    <label className="field-label">Budget amount<input name="amount" type="number" min="0.01" step="0.01" required defaultValue={edit ? (edit.amount_paise / 100).toFixed(2) : ''} /></label>
    <label className="field-label field-wide">Budget category<select name="category" defaultValue={edit?.category ?? 'Overall'}><option>Overall</option>{categories.map((category) => <option key={category}>{category}</option>)}</select></label>
    <div className="field-wide dialog-actions"><Status error={action.error} /><button className="button button-primary" disabled={action.busy}>Save budget</button></div>
  </form>
}

export function Budgets({ timezone }: { timezone: string }) {
  const [month, setMonth] = useState(() => currentAppDate(timezone).slice(0, 7))
  const [edit, setEdit] = useState<Budget | 'new'>()
  const [removing, setRemoving] = useState<Budget>()
  const resource = useResource<Budget[]>(`/budgets?month=${month}`)
  function group(title: string, rows: Budget[]) {
    return <section className="page-section"><h2>{title}</h2>{rows.length ? <div className="tile-grid">{rows.map((budget) =>
      <Card key={budget.id} title={budget.category === 'Overall' ? 'Overall monthly budget' : budget.category}
        action={<div className="actions"><button className="text-button" onClick={() => setEdit(budget)}>Edit</button><button className="text-button expense" onClick={() => setRemoving(budget)}>Delete</button></div>}>
        <BudgetUsage budget={budget} />
      </Card>)}</div> : <p className="empty-state">No budgets set.</p>}</section>
  }
  return <>
    <PageHeader title="Budgets" detail="Set monthly limits and track spending as transactions change." actions={<><MonthSelect value={month} onChange={setMonth} /><button className="button button-primary" onClick={() => setEdit('new')}><Plus size={16} /> Add budget</button></>} />
    <Status loading={resource.loading} error={resource.error} />
    {resource.data && <>{group('Overall budget', resource.data.filter((item) => item.category === 'Overall'))}{group('Category budgets', resource.data.filter((item) => item.category !== 'Overall'))}</>}
    {edit && <Dialog title={edit === 'new' ? 'Add budget' : 'Edit budget'} onClose={() => setEdit(undefined)}>
      <BudgetForm month={month} edit={edit === 'new' ? undefined : edit} saved={(next) => { setEdit(undefined); setMonth(next); resource.refresh() }} />
    </Dialog>}
    {removing && <Confirm title="Delete budget?" detail={`Remove the ${removing.category} budget for ${removing.month}?`} onClose={() => setRemoving(undefined)} action={async () => {
      await apiRequest(`/budgets/${removing.id}`, { method: 'DELETE' }); setRemoving(undefined); resource.refresh()
    }} />}
  </>
}
