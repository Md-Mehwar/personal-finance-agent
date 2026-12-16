import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Budget, Daily, MonthTotal } from '../types-finance'
import { formatMoney, monthLabel } from '../utils'

const colors = Array.from({ length: 10 }, (_, index) => `var(--chart-${index + 1})`)
const tooltip = { background: 'var(--surface)', color: 'var(--text)', border: '1px solid var(--border)', borderRadius: 10 }
const ticks = { fill: 'var(--muted)', fontSize: 11 }
const grid = 'var(--border)'
const currency = (value: unknown) => formatMoney(Number(value))
const conciseMoney = new Intl.NumberFormat('en-IN', { notation: 'compact', maximumFractionDigits: 1 })
const axisMoney = (paise: number) => `₹${conciseMoney.format(paise / 100)}`
const monthTick = (value: string) => monthLabel(value).slice(0, 3)

export function CategoryChart({ totals }: { totals: Record<string, number> }) {
  const rows = Object.entries(totals).map(([name, value]) => ({ name, value }))
  if (!rows.length) return <p className="empty-state">No spending recorded for this month</p>
  return <div className="category-chart"><div className="chart-box">
    <ResponsiveContainer width="100%" height="100%">
      <PieChart><Pie data={rows} dataKey="value" nameKey="name" innerRadius="62%" outerRadius="84%" paddingAngle={rows.length > 1 ? 3 : 0} stroke="none" isAnimationActive={false}>
        {rows.map((row, index) => <Cell key={row.name} fill={colors[index % colors.length]} />)}
      </Pie><Tooltip contentStyle={tooltip} itemStyle={ticks} formatter={currency} /></PieChart>
    </ResponsiveContainer></div>
    <ul className="category-list">{rows.map((row, index) => <li key={row.name}><span className="legend-dot" style={{ backgroundColor: colors[index % colors.length] }} /><span>{row.name}</span><strong>{formatMoney(row.value)}</strong></li>)}</ul>
  </div>
}

export function ComparisonChart({ rows }: { rows: MonthTotal[] }) {
  return <div className="chart-box"><ResponsiveContainer width="100%" height="100%">
    <BarChart data={rows} margin={{ left: 4, right: 8, top: 8 }}>
      <CartesianGrid stroke={grid} vertical={false} /><XAxis dataKey="month" tickFormatter={monthTick} tick={ticks} /><YAxis tickFormatter={axisMoney} tick={ticks} width={58} />
      <Tooltip contentStyle={tooltip} labelFormatter={(value) => monthLabel(String(value))} formatter={currency} /><Legend />
      <Bar dataKey="income_paise" name="Income" fill="var(--chart-2)" radius={[4, 4, 0, 0]} isAnimationActive={false} />
      <Bar dataKey="expense_paise" name="Expenses" fill="var(--chart-1)" radius={[4, 4, 0, 0]} isAnimationActive={false} />
    </BarChart>
  </ResponsiveContainer></div>
}

export function DailyChart({ rows }: { rows: Daily[] }) {
  return rows.some((day) => day.expense_paise > 0) ? <div className="chart-box"><ResponsiveContainer width="100%" height="100%">
    <LineChart data={rows} margin={{ left: 4, right: 8, top: 8 }}>
      <CartesianGrid stroke={grid} vertical={false} /><XAxis dataKey="date" tickFormatter={(value) => value.slice(5)} tick={ticks} minTickGap={14} />
      <YAxis tickFormatter={axisMoney} tick={ticks} width={58} /><Tooltip contentStyle={tooltip} formatter={currency} />
      <Line dataKey="expense_paise" name="Expenses" stroke="var(--chart-1)" strokeWidth={2.5} dot={rows.length <= 1} isAnimationActive={false} />
    </LineChart>
  </ResponsiveContainer></div> : <p className="empty-state">No daily spending in this period.</p>
}

export function SavingsChart({ rows }: { rows: MonthTotal[] }) {
  return <div className="chart-box"><ResponsiveContainer width="100%" height="100%">
    <LineChart data={rows} margin={{ left: 4, right: 8, top: 8 }}>
      <CartesianGrid stroke={grid} vertical={false} /><XAxis dataKey="month" tickFormatter={monthTick} tick={ticks} minTickGap={12} />
      <YAxis tickFormatter={axisMoney} tick={ticks} width={58} /><Tooltip contentStyle={tooltip} formatter={currency} labelFormatter={(value) => monthLabel(String(value))} />
      <Line dataKey="net_savings_paise" name="Net savings" stroke="var(--chart-2)" strokeWidth={2.5} isAnimationActive={false} />
    </LineChart>
  </ResponsiveContainer></div>
}

export function BudgetChart({ budgets }: { budgets: Budget[] }) {
  return budgets.length ? <div className="chart-box"><ResponsiveContainer width="100%" height="100%">
    <BarChart data={budgets} layout="vertical" margin={{ left: 4, right: 8 }}>
      <CartesianGrid stroke={grid} horizontal={false} /><XAxis type="number" tickFormatter={(value) => `${value}%`} tick={ticks} />
      <YAxis type="category" dataKey="category" tick={ticks} width={90} /><Tooltip contentStyle={tooltip} formatter={(value) => `${value}%`} />
      <Bar dataKey="used_percent" name="Budget used" isAnimationActive={false}>{budgets.map((item) => <Cell key={item.id} fill={item.exceeded_paise ? 'var(--negative)' : 'var(--chart-1)'} />)}</Bar>
    </BarChart>
  </ResponsiveContainer></div> : <p className="empty-state">Set a budget to see its utilization.</p>
}
