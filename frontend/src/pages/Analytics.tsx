import { useState } from 'react'
import { CategoryChart, ComparisonChart, DailyChart, SavingsChart } from '../components/Charts'
import { Card, MonthSelect, PageHeader, Status } from '../components/UI'
import { queryString, useResource } from '../services/resource'
import type { Analytics as AnalyticsData } from '../types-finance'
import { currentAppDate, dateLabel, formatMoney, monthLabel } from '../utils'
import { TransactionTable } from './Transactions'

export function PeriodFields({ timezone, onChange }: { timezone: string; onChange: (query: Record<string, string | number>) => void }) {
  const today = currentAppDate(timezone)
  const [selection, setSelection] = useState({ period: 'month', month: today.slice(0, 7), year: Number(today.slice(0, 4)), start: `${today.slice(0, 7)}-01`, end: today })
  function set(next: typeof selection) {
    setSelection(next)
    if (next.period === 'custom' && (!next.start || !next.end || next.start > next.end)) return
    onChange(next.period === 'month' ? { period: 'month', month: next.month }
      : next.period === 'year' ? { period: 'year', year: next.year } : { period: 'custom', start: next.start, end: next.end })
  }
  return <div className="period-fields actions">
    <label className="field-label">Period<select value={selection.period} onChange={(event) => set({ ...selection, period: event.target.value })}>
      <option value="month">Month</option><option value="year">Year</option><option value="custom">Custom date range</option>
    </select></label>
    {selection.period === 'month' && <MonthSelect value={selection.month} onChange={(month) => set({ ...selection, month })} />}
    {selection.period === 'year' && <label className="field-label">Year<input type="number" min={1} max={9999} value={selection.year || ''} onChange={(event) => {
      const year = Number(event.target.value)
      if (year && event.target.validity.valid) set({ ...selection, year })
      else setSelection({ ...selection, year })
    }} /></label>}
    {selection.period === 'custom' && <><label className="field-label">From date<input type="date" value={selection.start} onChange={(event) => set({ ...selection, start: event.target.value })} /></label>
      <label className="field-label">To date<input type="date" value={selection.end} onChange={(event) => set({ ...selection, end: event.target.value })} /></label>
      {selection.start > selection.end && <small role="alert" className="error">Choose an end date on or after the start date.</small>}</>}
  </div>
}

export default function Analytics({ timezone }: { timezone: string }) {
  const [period, setPeriod] = useState<Record<string, string | number>>({ period: 'month' })
  const resource = useResource<AnalyticsData>(`/analytics?${queryString(period)}`)
  const data = resource.data
  const summary = data?.summary
  return <>
    <PageHeader title="Analytics" detail="Compare income, spending patterns, and net savings." actions={<PeriodFields timezone={timezone} onChange={setPeriod} />} />
    <Status loading={resource.loading} error={resource.error} />
    {data && summary && <><div className="summary-grid">
      <article className="metric-card"><span>Total income</span><strong>{formatMoney(summary.income_paise)}</strong></article>
      <article className="metric-card"><span>Total expenses</span><strong>{formatMoney(summary.expense_paise)}</strong></article>
      <article className="metric-card"><span>Net savings</span><strong>{formatMoney(summary.net_savings_paise)}</strong></article>
      <article className="metric-card"><span>Average daily expenditure</span><strong>{formatMoney(summary.average_daily_paise)}</strong></article>
      <article className="metric-card"><span>Highest spending day</span><strong>{summary.highest_spending_day ? formatMoney(summary.highest_spending_day.expense_paise) : '—'}</strong>{summary.highest_spending_day && <small>{dateLabel(summary.highest_spending_day.date)}</small>}</article>
      <article className="metric-card"><span>Month-over-month expenses</span><strong>{data.comparison.expense_change_percent === null ? 'No baseline' : `${data.comparison.expense_change_percent}%`}</strong><small>{monthLabel(data.comparison.current_month)}{data.comparison.matched_days ? ' · matching days' : ''}</small></article>
    </div>
    <div className="chart-grid">
      <Card title="Last six months of spending"><ComparisonChart rows={data.trend.slice(-6)} /></Card>
      <Card title="Twelve-month income versus expenses"><ComparisonChart rows={data.trend} /></Card>
      <Card title="Spending by category"><CategoryChart totals={summary.category_totals} /></Card>
      <Card title="Daily spending patterns"><DailyChart rows={summary.daily} /></Card>
      <Card title="Twelve-month net savings"><SavingsChart rows={data.trend} /></Card>
      <Card title="Insights">{data.insights.length ? <ul className="insights">{data.insights.map((item) => <li key={item}>{item}</li>)}</ul> : <p className="empty-state">Record transactions to see spending insights.</p>}</Card>
    </div>
    <Card title="Largest transactions"><TransactionTable rows={data.largest_transactions} /></Card></>}
  </>
}
