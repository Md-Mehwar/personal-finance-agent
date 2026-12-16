import { useState } from 'react'
import { currentAppDate } from '../utils'
import { MonthSelect } from './UI'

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
