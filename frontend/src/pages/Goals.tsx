import { useState, type FormEvent } from 'react'
import { Plus } from 'lucide-react'
import { Card, Confirm, Dialog, PageHeader, Status, useAction, useRequestKey } from '../components/UI'
import { apiRequest } from '../services/api'
import { useResource } from '../services/resource'
import type { Contribution, Goal } from '../types-finance'
import { currentAppDate, dateLabel, formatMoney } from '../utils'

function GoalForm({ goal, saved }: { goal?: Goal; saved: () => void }) {
  const action = useAction()
  const requestKey = useRequestKey()
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    const body = JSON.stringify({ ...fields, completed: fields.completed === 'on' })
    void action.run(async () => {
      await apiRequest(goal ? `/goals/${goal.id}` : '/goals', { method: goal ? 'PUT' : 'POST', body, headers: { 'Idempotency-Key': requestKey.keyFor(body) } })
      saved()
    })
  }
  return <form className="form-grid" onSubmit={submit}>
    <label className="field-label field-wide">Goal name<input name="name" required maxLength={120} defaultValue={goal?.name} /></label>
    <label className="field-label">Target amount<input name="target" type="number" step=".01" min=".01" max="1000000000" required defaultValue={goal ? (goal.target_paise / 100).toFixed(2) : ''} /></label>
    <label className="field-label">Target date<input name="target_date" type="date" required defaultValue={goal?.target_date} /></label>
    <label className="field-label">Initial saved amount<input name="initial" type="number" step=".01" min="0" max="1000000000" required defaultValue={goal ? (goal.initial_paise / 100).toFixed(2) : '0'} /></label>
    <label className="field-label field-wide">Description <span className="muted">(optional)</span><textarea name="description" maxLength={1000} defaultValue={goal?.description ?? ''} rows={3} /></label>
    {goal && <label className="check field-wide"><input type="checkbox" name="completed" defaultChecked={goal.manually_completed} /> Mark completed</label>}
    <div className="field-wide dialog-actions"><Status error={action.error} /><button className="button button-primary" disabled={action.busy}>Save goal</button></div>
  </form>
}

function Contributions({ goal, today, changed }: { goal: Goal; today: string; changed: () => void }) {
  const [editing, edit] = useState<Contribution>()
  const [removing, remove] = useState<Contribution>()
  const action = useAction()
  const requestKey = useRequestKey()
  const path = `/goals/${goal.id}/contributions`
  const resource = useResource<Contribution[]>(path)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const body = JSON.stringify(Object.fromEntries(new FormData(form)))
    void action.run(async () => {
      const key = requestKey.keyFor(body)
      await apiRequest(editing ? `${path}/${editing.id}` : path,
        { method: editing ? 'PUT' : 'POST', body, headers: { 'Idempotency-Key': key } })
      edit(undefined)
      requestKey.clear()
      form.reset()
      resource.refresh()
      changed()
    })
  }
  return <>
    <p className="muted">Contributions allocate savings to this goal.</p>
    <form className="form-grid" key={editing?.id || 'new'} onSubmit={submit}>
      <label className="field-label">Contribution amount<input name="amount" type="number" step=".01" min=".01" required defaultValue={editing ? (editing.amount_paise / 100).toFixed(2) : ''} /></label>
      <label className="field-label">Contribution date<input name="date" type="date" max={today} defaultValue={editing?.date ?? today} required /></label>
      <label className="field-label field-wide">Notes <span className="muted">(optional)</span><input name="notes" defaultValue={editing?.notes ?? ''} maxLength={1000} /></label>
      <div className="field-wide dialog-actions"><Status error={action.error} />
        {editing && <button type="button" className="button button-soft" onClick={() => edit(undefined)}>Cancel edit</button>}
        <button className="button button-primary" disabled={action.busy}>{editing ? 'Save contribution' : 'Add contribution'}</button>
      </div>
    </form>
    <section className="page-section"><h3>Contribution history</h3><Status loading={resource.loading} error={resource.error} />
      {resource.data?.length === 0 && <p className="empty-state">No contributions yet.</p>}
      <ul className="plain-list">{resource.data?.map((row) => <li key={row.id}><div><strong>{formatMoney(row.amount_paise)}</strong><small>{dateLabel(row.date)}{row.notes ? ` · ${row.notes}` : ''}</small></div>
        <div className="actions"><button className="text-button" onClick={() => edit(row)}>Edit</button><button className="text-button expense" onClick={() => remove(row)}>Delete</button></div></li>)}</ul>
    </section>
    {removing && <Confirm title="Delete contribution?" detail={`Remove the ${formatMoney(removing.amount_paise)} contribution from this goal?`} onClose={() => remove(undefined)} action={async () => {
      await apiRequest(`${path}/${removing.id}`, { method: 'DELETE' }); remove(undefined); edit(undefined); resource.refresh(); changed()
    }} />}
  </>
}

export function Goals({ timezone }: { timezone: string }) {
  const resource = useResource<Goal[]>('/goals')
  const [editing, edit] = useState<Goal | 'new'>()
  const [view, setView] = useState<Goal>()
  const [removing, remove] = useState<Goal>()
  return <>
    <PageHeader title="Savings goals" detail="Track how much you’ve allocated toward each target." actions={<button className="button button-primary" onClick={() => edit('new')}><Plus size={16} /> Add goal</button>} />
    <Status loading={resource.loading} error={resource.error} />
    {resource.data?.length === 0 && <p className="empty-state">No savings goals yet.</p>}
    <div className="tile-grid">{resource.data?.map((goal) => <Card title={goal.name} key={goal.id} action={<span className={`badge ${goal.completed ? 'income' : goal.expired ? 'expense' : ''}`}>{goal.completed ? 'Completed' : goal.expired ? 'Target date passed' : 'In progress'}</span>}>
      {goal.description && <p className="muted">{goal.description}</p>}
      <div className="metric-row"><span>Saved <strong>{formatMoney(goal.saved_paise)}</strong></span><span>Target <strong>{formatMoney(goal.target_paise)}</strong></span></div>
      <progress max={100} value={Math.min(goal.progress_percent, 100)} aria-label={`${goal.name} progress`} />
      <div className="metric-row"><span>{goal.progress_percent}% saved</span><strong>{formatMoney(goal.remaining_paise)} left</strong></div>
      <dl className="detail-list"><dt>Target date</dt><dd>{dateLabel(goal.target_date)} · {goal.days_remaining} days left</dd>
        <dt>Suggested monthly</dt><dd>{goal.suggested_monthly_paise === null ? 'Unavailable' : formatMoney(goal.suggested_monthly_paise)}</dd></dl>
      <div className="actions"><button onClick={() => setView(goal)} className="button button-soft">Contributions</button><button className="text-button" onClick={() => edit(goal)}>Edit</button><button className="text-button expense" onClick={() => remove(goal)}>Delete</button></div>
    </Card>)}</div>
    {editing && <Dialog title={editing === 'new' ? 'Add savings goal' : 'Edit savings goal'} onClose={() => edit(undefined)}><GoalForm goal={editing === 'new' ? undefined : editing} saved={() => { edit(undefined); resource.refresh() }} /></Dialog>}
    {view && <Dialog title={`${view.name} contributions`} onClose={() => setView(undefined)}><Contributions goal={view} today={currentAppDate(timezone)} changed={resource.refresh} /></Dialog>}
    {removing && <Confirm title="Delete savings goal?" detail={`Delete “${removing.name}” and its contribution history?`} onClose={() => remove(undefined)} action={async () => {
      await apiRequest(`/goals/${removing.id}`, { method: 'DELETE' }); remove(undefined); resource.refresh()
    }} />}
  </>
}
