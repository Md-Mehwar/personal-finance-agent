import { useState } from 'react'
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'
import { ExpenseForm } from '../components/ExpenseForm'
import { Card, MonthSelect, PageHeader, Status } from '../components/UI'
import { useResource } from '../services/resource'
import type { LedgerPage } from '../types-finance'
import type { MonthlyStats, User } from '../types'
import { currentAppDate, formatMoney, monthLabel } from '../utils'
import { TransactionTable } from './Transactions'

export const chartColors = ['#818cf8', '#2dd4bf', '#fb923c', '#60a5fa', '#e879f9', '#facc15', '#f87171', '#34d399', '#a78bfa', '#c084fc']
export const tooltipStyle = { background: 'var(--surface)', color: 'var(--text)', border: '1px solid var(--border)', borderRadius: 10 }

export function CategoryChart({ totals }: { totals: Record<string, number> }) {
  const rows = Object.entries(totals).sort((a, b) => b[1] - a[1]).map(([name, value]) => ({ name, value }))
  if (!rows.length) return <p className="empty-state">No spending recorded for this month</p>
  return <div className="category-chart"><div className="chart-box">
    <ResponsiveContainer width="100%" height="100%">
      <PieChart><Pie data={rows} dataKey="value" nameKey="name" innerRadius="62%" outerRadius="84%" paddingAngle={3} stroke="none" isAnimationActive={false}>
        {rows.map((row, index) => <Cell key={row.name} fill={chartColors[index % chartColors.length]} />)}
      </Pie><Tooltip contentStyle={tooltipStyle} formatter={(value) => formatMoney(Number(value))} /></PieChart>
    </ResponsiveContainer></div>
    <ul className="category-list">{rows.map((row, index) => <li key={row.name}><span className="legend-dot" style={{ backgroundColor: chartColors[index % chartColors.length] }} /><span>{row.name}</span><strong>{formatMoney(row.value)}</strong></li>)}</ul>
  </div>
}

export default function Dashboard({ user, timezone }: { user: User; timezone: string }) {
  const [month, setMonth] = useState(() => currentAppDate(timezone).slice(0, 7))
  const monthly = useResource<MonthlyStats>(`/stats/monthly?month=${month}`)
  const recent = useResource<LedgerPage>('/transactions?page_size=8')
  const label = monthLabel(month)
  return <>
    <PageHeader title={`Good to see you, ${user.name.split(' ')[0]}.`} detail={`Your financial overview for ${label}.`} actions={<MonthSelect value={month} onChange={setMonth} />} />
    <Status error={monthly.error} loading={monthly.loading} />
    {monthly.data && <section className="summary-grid" aria-label={`${label} summary`}>
      <article className="metric-card summary-primary"><span>Total expenses</span><strong>{formatMoney(monthly.data.total_paise)}</strong></article>
      <article className="metric-card"><span>Expenses recorded</span><strong>{monthly.data.expense_count}</strong></article>
    </section>}
    <div className="chart-grid">
      <Card title="Spending breakdown">{monthly.data && <CategoryChart totals={monthly.data.category_totals} />}</Card>
      <Card title="Add an expense"><ExpenseForm timezone={timezone} onSaved={() => { monthly.refresh(); recent.refresh() }} /></Card>
    </div>
    <Card title="Recent transactions"><Status error={recent.error} loading={recent.loading} />{recent.data && <TransactionTable rows={recent.data.items} />}</Card>
  </>
}
