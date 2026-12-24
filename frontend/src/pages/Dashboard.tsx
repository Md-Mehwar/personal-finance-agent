import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { BudgetChart, CategoryChart, ComparisonChart, DailyChart, SavingsChart } from '../components/Charts'
import { ExpenseForm } from '../components/ExpenseForm'
import { Card, Dialog, MonthSelect, PageHeader, Status, useAction } from '../components/UI'
import { apiRequest } from '../services/api'
import { useResource } from '../services/resource'
import type { Overview } from '../types-finance'
import type { User } from '../types'
import { currentAppDate, dateLabel, formatMoney, monthLabel } from '../utils'
import { budgetLabels } from './Budgets'
import { TransactionTable } from './Transactions'

export default function Dashboard({ user, timezone, initialMonth, sampleAvailable, onSample }: {
  user: User; timezone: string; initialMonth?: string; sampleAvailable?: boolean; onSample: () => void
}) {
  const [showSample, setShowSample] = useState(false)
  const sample = useAction()
  const [month, setMonth] = useState(() => initialMonth ?? currentAppDate(timezone).slice(0, 7))
  const resource = useResource<Overview>(`/overview?month=${month}`)
  const insights = useResource<Array<{ id: string; message: string; path: string }>>(`/insights?month=${month}`)
  useEffect(() => {
    function refresh() { resource.refresh(); insights.refresh() }
    window.addEventListener('pfa:financial-change', refresh)
    return () => window.removeEventListener('pfa:financial-change', refresh)
  }, [resource.refresh, insights.refresh])
  const label = monthLabel(month)
  const overview = resource.data
  const summary = overview?.summary
  const overall = overview?.budgets.find((item) => item.category === 'Overall')
  const warnings = overview?.budgets.filter((item) => item.status !== 'normal') ?? []
  return <>
    <PageHeader title={`Good to see you, ${user.name.split(' ')[0]}.`} detail={`Your financial overview for ${label}.`} actions={<MonthSelect value={month} onChange={setMonth} />} />
    {sampleAvailable && summary?.transaction_count === 0 && <Card title="Explore with sample data" action={<button className="button button-soft" onClick={() => setShowSample(true)}>Load sample data</button>}>
      <p className="muted">Try a fictional salary, three expenses, a budget and a savings goal in your own account.</p>
    </Card>}
    {showSample && <Dialog title="Add sample data?" onClose={() => { if (!sample.busy) setShowSample(false) }}>
      <p>This adds six sample records to your empty account once. You can edit or delete them individually.</p>
      <Status error={sample.error} />
      <div className="dialog-actions">
        <button className="button button-soft" disabled={sample.busy} onClick={() => setShowSample(false)}>Cancel</button>
        <button className="button button-primary" disabled={sample.busy} onClick={() => void sample.run(async () => {
          await apiRequest('/settings/sample', { method: 'POST', body: JSON.stringify({ confirm: true }) })
          setMonth(currentAppDate(timezone).slice(0, 7))
          setShowSample(false)
          onSample()
        })}>Add sample data</button>
      </div>
    </Dialog>}
    <Status error={resource.error} loading={resource.loading} />
    {overview && summary && <section className="summary-grid" aria-label={`${label} summary`}>
      <article className="metric-card"><span>Total income</span><strong className="income">{formatMoney(summary.income_paise)}</strong></article>
      <article className="metric-card summary-primary"><span>Total expenses</span><strong>{formatMoney(summary.expense_paise)}</strong></article>
      <article className="metric-card"><span>Net savings</span><strong className={summary.net_savings_paise < 0 ? 'expense' : 'income'}>{formatMoney(summary.net_savings_paise)}</strong><small>Income minus recorded expenses</small></article>
      <article className="metric-card"><span>Savings rate</span><strong>{summary.savings_rate === null ? 'Unavailable' : `${summary.savings_rate}%`}</strong>{summary.savings_rate === null && <small>No recorded income</small>}</article>
      <article className="metric-card"><span>Overall budget remaining</span><strong>{overall ? formatMoney(overall.remaining_paise) : '—'}</strong><small>{overall ? overall.exceeded_paise > 0 ? `${formatMoney(overall.exceeded_paise)} over budget` : `${overall.used_percent}% used` : 'No overall budget'}</small></article>
      <article className="metric-card"><span>Transactions</span><strong>{summary.transaction_count}</strong></article>
    </section>}
    {overview && summary && <>
      {insights.data && insights.data.length > 0 && <Card title="Financial insights">
        <ul className="plain-list">{insights.data.map((insight) => <li key={insight.id}><Link className="text-button" to={insight.path}>{insight.message}</Link></li>)}</ul>
      </Card>}
      <div className="chart-grid">
        <Card title="Income versus expenses"><ComparisonChart rows={overview.trend} /></Card>
        <Card title="Spending breakdown"><CategoryChart totals={summary.category_totals} /></Card>
        <Card title="Daily spending"><DailyChart rows={summary.daily} /></Card>
        <Card title="Net savings trend"><SavingsChart rows={overview.trend} /></Card>
        <Card title="Budget utilization" action={<Link className="text-button" to="/budgets">Manage budgets</Link>}><BudgetChart budgets={overview.budgets} /></Card>
        <Card title="Add an expense"><ExpenseForm timezone={timezone} onSaved={resource.refresh} /></Card>
      </div>
      <div className="chart-grid">
        <Card title="Previous-month comparison">
          {overview.comparison.previous ? <><p className="muted">{overview.comparison.matched_days ? 'Matching days through today' : 'Full calendar months'}</p>
            <p>Expenses <strong>{overview.comparison.expense_change_percent === null ? 'No baseline' : `${overview.comparison.expense_change_percent > 0 ? '+' : ''}${overview.comparison.expense_change_percent}%`}</strong></p>
            <p>Income <strong>{overview.comparison.income_change_percent === null ? 'No baseline' : `${overview.comparison.income_change_percent > 0 ? '+' : ''}${overview.comparison.income_change_percent}%`}</strong></p></>
            : <p className="empty-state">No transactions in the comparison period.</p>}
        </Card>
        <Card title="Budget warnings">{warnings.length ? <ul className="plain-list">{warnings.map((item) => <li key={item.id}><strong>{item.category}</strong><span className="warning">{budgetLabels[item.status]} · {item.used_percent}% used</span></li>)}</ul>
          : <p className="empty-state">No budget warnings for this month.</p>}</Card>
        <Card title="Upcoming and overdue payments" action={<Link className="text-button" to="/recurring">View schedules</Link>}>
          {overview.upcoming.length ? <ul className="plain-list">{overview.upcoming.map((item) => <li key={item.id}><span><strong>{item.description}</strong><small>{item.status} · {dateLabel(item.next_due_date!)}</small></span><strong>{formatMoney(item.amount_paise)}</strong></li>)}</ul> : <p className="empty-state">Nothing due within the next seven days.</p>}
        </Card>
        <Card title="Savings goals" action={<Link className="text-button" to="/goals">View goals</Link>}>
          {overview.goals.length ? <ul className="plain-list">{overview.goals.map((goal) => <li key={goal.id}><span><strong>{goal.name}</strong><small>{formatMoney(goal.saved_paise)} of {formatMoney(goal.target_paise)}</small></span><strong>{goal.progress_percent}%</strong></li>)}</ul> : <p className="empty-state">No savings goals yet.</p>}
        </Card>
      </div>
      <Card title="Recent transactions" action={<Link className="text-button" to="/transactions">View ledger</Link>}><TransactionTable rows={overview.recent} /></Card>
      <Card title="Largest expenses this month"><TransactionTable rows={overview.largest_expenses} /></Card>
    </>}
  </>
}
