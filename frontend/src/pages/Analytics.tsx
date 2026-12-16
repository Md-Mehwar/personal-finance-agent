import { useState } from 'react'
import { CategoryChart, CategoryComparison, ComparisonChart, DailyChart, SavingsChart } from '../components/Charts'
import { Card, PageHeader, Status } from '../components/UI'
import { queryString, useResource } from '../services/resource'
import type { Analytics as AnalyticsData } from '../types-finance'
import { dateLabel, formatMoney, monthLabel } from '../utils'
import { TransactionTable } from './Transactions'
import { PeriodFields } from '../components/PeriodFields'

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
      <Card title="Monthly category comparison"><CategoryComparison comparison={data.comparison} /></Card>
      <Card title="Daily spending patterns"><DailyChart rows={summary.daily} /></Card>
      <Card title="Twelve-month net savings"><SavingsChart rows={data.trend} /></Card>
      <Card title="Insights">{data.insights.length ? <ul className="insights">{data.insights.map((item) => <li key={item}>{item}</li>)}</ul> : <p className="empty-state">Record transactions to see spending insights.</p>}</Card>
    </div>
    <Card title="Largest transactions"><TransactionTable rows={data.largest_transactions} /></Card></>}
  </>
}
