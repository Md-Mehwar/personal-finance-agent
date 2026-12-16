import { useEffect, useMemo, useState } from 'react'
import {
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
} from 'recharts'
import { ExpenseForm } from '../components/ExpenseForm'
import { SpendingChat } from '../components/SpendingChat'
import { ApiError, getExpenses, getMonthlyStats } from '../services/api'
import type { Expense, MonthlyStats, User } from '../types'
import { currentAppDate, dateLabel, formatMoney, monthLabel } from '../utils'

const chartColors = ['#2b7764', '#7cae9b', '#cf9d60', '#8295a1', '#d38674', '#a18bb8', '#c4b779', '#6b9cb2', '#b87f98', '#849a67']

export default function Dashboard({ user, timezone, onLogout }: { user: User; timezone: string; onLogout: () => Promise<void> }) {
  const currentMonth = currentAppDate(timezone).slice(0, 7)
  const [month, setMonth] = useState(currentMonth)
  const [stats, setStats] = useState<MonthlyStats | null>(null)
  const [expenses, setExpenses] = useState<Expense[]>([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [logoutBusy, setLogoutBusy] = useState(false)
  const [toast, setToast] = useState('')
  const [refresh, setRefresh] = useState(0)

  useEffect(() => {
    let active = true
    setLoading(true)
    setLoadError('')
    void Promise.all([getMonthlyStats(month), getExpenses()]).then(([monthly, recent]) => {
      if (active) {
        setStats(monthly)
        setExpenses(recent.items)
      }
    }).catch((error: unknown) => {
      if (active) setLoadError(error instanceof ApiError ? error.message : 'Could not load this month. Please retry.')
    }).finally(() => {
      if (active) setLoading(false)
    })
    return () => { active = false }
  }, [month, refresh])

  useEffect(() => {
    if (!toast) return
    const timer = window.setTimeout(() => setToast(''), 3500)
    return () => window.clearTimeout(timer)
  }, [toast])

  const monthly = stats?.month === month ? stats : null
  const loadingSummary = loading || (!monthly && !loadError)
  const categories = useMemo(() => Object.entries(monthly?.category_totals ?? {})
    .filter((entry): entry is [string, number] => typeof entry[1] === 'number' && entry[1] > 0)
    .sort((a, b) => b[1] - a[1]), [monthly])

  async function handleLogout() {
    setLogoutBusy(true)
    try { await onLogout() } catch { setToast('Could not sign out. Please try again.') }
    finally { setLogoutBusy(false) }
  }

  function savedExpense(expense: Expense) {
    setToast(`Expense saved for ${monthLabel(expense.expense_date.slice(0, 7))}.`)
    setRefresh((value) => value + 1)
  }

  const selectedMonthName = monthLabel(month)
  const topCategory = categories[0]

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand-lockup app-brand" href="#top"><span className="brand-mark" aria-hidden="true">₹</span><span>Personal Finance Agent</span></a>
        <nav className="top-nav" aria-label="Main navigation"><a className="nav-active" href="#overview">Overview</a><a href="#transactions">Transactions</a><a href="#assistant-title">Ask My Spending</a></nav>
        <div className="topbar-account">
          <div className="account-avatar" aria-hidden="true">{user.name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join('').toUpperCase()}</div>
          <div className="account-copy"><strong>{user.name}</strong><span>{user.email}</span></div>
          <button className="signout-button" onClick={() => void handleLogout()} disabled={logoutBusy}>{logoutBusy ? '…' : 'Sign out'}</button>
        </div>
      </header>

      <main className="dashboard-content" id="top">
        <section className="page-heading" id="overview">
          <div><h1>Good to see you, {user.name.split(' ')[0]}<span className="heading-period">.</span></h1><p>Your spending overview for {selectedMonthName}.</p></div>
          <label className="month-picker"><span>VIEWING PERIOD</span><input aria-label="Select month" type="month" min="0001-01" max="9999-12" value={month} onChange={(event) => setMonth(event.target.validity.valid && event.target.value ? event.target.value : currentMonth)} /></label>
        </section>

        {loadError && <div className="page-error" role="alert"><span>{loadError}</span><button className="button button-soft" onClick={() => setRefresh((value) => value + 1)}>Retry</button></div>}

        <section className="summary-grid" aria-label={`${selectedMonthName} summary`} aria-busy={loadingSummary}>
          <article className="summary-card summary-primary">
            <div className="summary-topline"><span>Total spent</span><span className="summary-icon">₹</span></div>
            <strong>{loadingSummary ? <span className="metric-skeleton" /> : monthly ? formatMoney(monthly.total_paise) : '—'}</strong>
            <small>{selectedMonthName} · all categories</small>
          </article>
          <article className="summary-card">
            <div className="summary-topline"><span>Expenses recorded</span><span className="summary-icon pale-icon">≋</span></div>
            <strong>{loadingSummary ? <span className="metric-skeleton" /> : monthly?.expense_count ?? '—'}</strong>
            <small>{selectedMonthName} · transactions</small>
          </article>
          <article className="summary-card">
            <div className="summary-topline"><span>Top category</span><span className="summary-icon pale-icon">↗</span></div>
            <strong className="top-category-value">{loadingSummary ? <span className="metric-skeleton" /> : topCategory?.[0] ?? '—'}</strong>
            <small>{!loadingSummary && (topCategory ? formatMoney(topCategory[1]) : monthly ? 'No category spending yet' : '')}</small>
          </article>
        </section>

        <section className="insight-grid">
          <article className="card chart-card">
            <div className="section-heading"><h2>Spending breakdown</h2><span className="quiet-label">{selectedMonthName}</span></div>
            {loadingSummary ? <div className="chart-loading"><span className="chart-skeleton" /><span className="chart-skeleton-lines" /></div> : categories.length ? (
              <div className="chart-layout">
                <div className="donut-wrap">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie data={categories.map(([name, value]) => ({ name, value }))} dataKey="value" nameKey="name" innerRadius="66%" outerRadius="88%" paddingAngle={3} stroke="none" isAnimationActive={false}>
                        {categories.map(([name], index) => <Cell key={name} fill={chartColors[index % chartColors.length]} />)}
                      </Pie>
                      <Tooltip formatter={(value) => formatMoney(Number(value))} contentStyle={{ borderRadius: 12, border: '1px solid #e7ece9', boxShadow: '0 8px 28px #172e2720', fontSize: 12 }} />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="donut-center"><span>TOTAL SPENT</span><strong>{formatMoney(monthly?.total_paise ?? 0)}</strong></div>
                </div>
                <div className="category-list">
                  {categories.map(([name, value], index) => (
                    <div className="category-row" key={name}><span className="category-swatch" aria-hidden="true" style={{ background: chartColors[index % chartColors.length] }} /><span className="category-name">{name}</span><strong>{formatMoney(value)}</strong></div>
                  ))}
                </div>
              </div>
            ) : <div className="empty-chart"><strong>{monthly ? 'No spending recorded for this month' : 'Spending breakdown unavailable'}</strong></div>}
          </article>

          <article className="card add-expense-card" id="add-expense">
            <div className="section-heading"><h2>Add an expense</h2></div>
            <ExpenseForm timezone={timezone} onSaved={savedExpense} />
          </article>
        </section>

        <section className="card transactions-card" id="transactions">
          <div className="section-heading"><h2>Recent transactions</h2><span className="transaction-count">All months</span></div>
          {loading ? <div className="table-loading"><span /><span /><span /></div> : expenses.length ? (
            <div className="table-scroll"><table><thead><tr><th>Description</th><th>Category</th><th>Date</th><th className="amount-heading">Amount</th></tr></thead><tbody>
              {expenses.slice(0, 8).map((expense) => <tr key={expense.id}><td><div className="transaction-description"><span className={`transaction-dot dot-${Math.abs(expense.category.length) % 5}`} /><strong>{expense.description}</strong></div></td><td><span className="category-tag">{expense.category}</span></td><td className="date-cell">{dateLabel(expense.expense_date)}</td><td className="amount-cell">{formatMoney(expense.amount_paise)}</td></tr>)}
            </tbody></table></div>
          ) : <div className="empty-table"><strong>{loadError ? 'Transactions unavailable' : 'No transactions yet'}</strong></div>}
        </section>

        <SpendingChat />
        <footer className="app-footer"><span>◈ Private by design</span><span>Figures are calculated from your saved expenses.</span></footer>
      </main>
      {toast && <div className="toast" role="status"><span>✓</span>{toast}</div>}
    </div>
  )
}
