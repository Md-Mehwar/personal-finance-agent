import { useState, type FormEvent } from 'react'
import { Plus } from 'lucide-react'
import { Card, Confirm, Dialog, PageHeader, Status, useAction, useRequestKey } from '../components/UI'
import { apiRequest } from '../services/api'
import { useResource } from '../services/resource'
import { categories } from '../types'
import { incomeCategories, type Kind, type Schedule } from '../types-finance'
import { currentAppDate, dateLabel, formatMoney } from '../utils'

function ScheduleForm({ schedule, timezone, saved }: { schedule?: Schedule; timezone: string; saved: () => void }) {
  const [kind, setKind] = useState<Kind>(schedule?.kind ?? 'expense')
  const action = useAction()
  const requestKey = useRequestKey()
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    const body = JSON.stringify({ ...fields, end_date: fields.end_date || null, active: schedule?.active ?? true })
    void action.run(async () => {
      await apiRequest(schedule ? `/recurring/${schedule.id}` : '/recurring', {
        method: schedule ? 'PUT' : 'POST', body, headers: { 'Idempotency-Key': requestKey.keyFor(body) },
      })
      saved()
    })
  }
  return <form className="form-grid" onSubmit={submit}>
    <label className="field-label field-wide">Description<input name="description" maxLength={240} required defaultValue={schedule?.description} /></label>
    <label className="field-label">Transaction type<select name="kind" value={kind} onChange={(event) => setKind(event.target.value as Kind)}><option value="expense">Expense</option><option value="income">Income</option></select></label>
    <label className="field-label">Category<select key={kind} name="category" defaultValue={schedule?.kind === kind ? schedule.category : (kind === 'income' ? 'Salary' : 'Other')}>
      {(kind === 'income' ? incomeCategories : categories).map((item) => <option key={item}>{item}</option>)}</select></label>
    <label className="field-label">Amount<input name="amount" type="number" min=".01" step=".01" required defaultValue={schedule ? (schedule.amount_paise / 100).toFixed(2) : ''} /></label>
    <label className="field-label">Frequency<select name="frequency" defaultValue={schedule?.frequency ?? 'monthly'}><option value="weekly">Weekly</option><option value="monthly">Monthly</option><option value="quarterly">Quarterly</option><option value="yearly">Yearly</option></select></label>
    <label className="field-label">Start date<input name="start_date" type="date" required defaultValue={schedule?.start_date ?? currentAppDate(timezone)} /></label>
    <label className="field-label">End date <span className="muted">(optional)</span><input name="end_date" type="date" defaultValue={schedule?.end_date ?? ''} /></label>
    <div className="field-wide dialog-actions"><Status error={action.error} /><button className="button button-primary" disabled={action.busy}>Save schedule</button></div>
  </form>
}

export function Recurring({ timezone }: { timezone: string }) {
  const resource = useResource<Schedule[]>('/recurring')
  const [editing, edit] = useState<Schedule | 'new'>()
  const [confirming, confirm] = useState<Schedule>()
  const [removing, remove] = useState<Schedule>()
  const action = useAction()
  function group(title: string, records: Schedule[]) {
    return <section className="page-section"><h2>{title}</h2>{!records.length && <p className="empty-state">No schedules.</p>}
      <div className="tile-grid">{records.map((row) => <Card key={row.id} title={row.description} action={<span className={`badge ${row.status === 'overdue' ? 'expense' : ''}`}>{row.status}</span>}>
        <strong className={row.kind}>{row.kind === 'income' ? '+' : '−'}{formatMoney(row.amount_paise)}</strong>
        <dl className="detail-list"><dt>Category</dt><dd>{row.category}</dd><dt>Frequency</dt><dd>{row.frequency}</dd><dt>Next due</dt><dd>{row.next_due_date ? dateLabel(row.next_due_date) : 'Ended'}</dd></dl>
        <div className="actions">
          {['due', 'overdue'].includes(row.status) && <button className="button button-primary" onClick={() => confirm(row)}>Confirm payment</button>}
          {row.next_due_date && <button className="button button-soft" disabled={action.busy} onClick={() => void action.run(async () => {
            await apiRequest(`/recurring/${row.id}/status`, { method: 'PATCH', body: JSON.stringify({ active: !row.active }) }); resource.refresh()
          })}>{row.active ? 'Pause' : 'Resume'}</button>}
          <button className="text-button" onClick={() => edit(row)}>Edit</button><button className="text-button expense" onClick={() => remove(row)}>Delete</button>
        </div></Card>)}</div></section>
  }
  return <>
    <PageHeader title="Recurring payments" detail="Schedule regular income and expenses, then confirm each occurrence when due." actions={<button className="button button-primary" onClick={() => edit('new')}><Plus size={16} /> Add schedule</button>} />
    <Status loading={resource.loading} error={resource.error ?? action.error} />
    {resource.data && <>{group('Due and overdue', resource.data.filter((item) => item.status === 'due' || item.status === 'overdue'))}
      {group('Upcoming', resource.data.filter((item) => item.status === 'upcoming'))}{group('Paused and ended', resource.data.filter((item) => item.status === 'paused' || item.status === 'ended'))}</>}
    {editing && <Dialog title={editing === 'new' ? 'Add recurring schedule' : 'Edit recurring schedule'} onClose={() => edit(undefined)}>
      <ScheduleForm schedule={editing === 'new' ? undefined : editing} timezone={timezone} saved={() => { edit(undefined); resource.refresh() }} /></Dialog>}
    {removing && <Confirm title="Delete schedule?" detail={`Delete the schedule for “${removing.description}”? Recorded transactions stay in your ledger.`} onClose={() => remove(undefined)} action={async () => {
      await apiRequest(`/recurring/${removing.id}`, { method: 'DELETE' }); remove(undefined); resource.refresh()
    }} />}
    {confirming && <ConfirmSchedule row={confirming} close={() => confirm(undefined)} saved={() => { confirm(undefined); resource.refresh() }} />}
  </>
}

function ConfirmSchedule({ row, close, saved }: { row: Schedule; close: () => void; saved: () => void }) {
  const action = useAction()
  return <Dialog title="Record scheduled transaction?" onClose={() => { if (!action.busy) close() }}>
    <p>Record {formatMoney(row.amount_paise)} for {row.description}, due {dateLabel(row.next_due_date!)}.</p>
    <Status error={action.error} /><div className="dialog-actions"><button className="button button-soft" disabled={action.busy} onClick={close}>Cancel</button>
      <button className="button button-primary" disabled={action.busy} onClick={() => void action.run(async () => {
        await apiRequest(`/recurring/${row.id}/confirm`, { method: 'POST', body: JSON.stringify({ due_date: row.next_due_date }) }); saved()
      })}>Record transaction</button></div>
  </Dialog>
}
