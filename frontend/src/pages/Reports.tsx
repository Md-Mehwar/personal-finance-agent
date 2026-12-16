import { useState } from 'react'
import { Download, FileUp } from 'lucide-react'
import { Card, PageHeader, Status, useAction } from '../components/UI'
import { apiRequest, downloadFile } from '../services/api'
import { queryString } from '../services/resource'
import type { CsvPreview } from '../types-finance'
import { dateLabel, formatMoney } from '../utils'
import { PeriodFields } from '../components/PeriodFields'

export function Reports({ timezone }: { timezone: string }) {
  const [period, setPeriod] = useState<Record<string, string | number>>({ period: 'month' })
  const [exportKind, setExportKind] = useState('')
  const [exportMonth, setExportMonth] = useState('')
  const [file, setFile] = useState<File>()
  const [preview, setPreview] = useState<CsvPreview>()
  const [result, setResult] = useState<{ imported: number; skipped: number }>()
  const downloads = useAction()
  const uploads = useAction()

  function exportCsv() {
    return downloadFile(`/transactions/export?${queryString({ kind: exportKind, month: exportMonth })}`, 'transactions.csv')
  }

  function upload(path: string) {
    return { url: `/transactions/import/${path}`, options: { method: 'POST', body: file, headers: { 'Content-Type': 'text/csv' } } }
  }

  return <>
    <PageHeader title="Reports" detail="Download a financial statement or transfer transactions with CSV." />
    <div className="chart-grid">
      <Card title="Download PDF report">
        <PeriodFields timezone={timezone} onChange={setPeriod} />
        <p className="muted transfer-copy">Includes income, expenses, net savings, budgets, and a transaction summary.</p>
        <button className="button button-primary" disabled={downloads.busy} onClick={() => void downloads.run(() => downloadFile(`/reports/pdf?${queryString(period)}`, 'financial-report.pdf'))}>
          <Download size={16} /> Download PDF
        </button>
      </Card>
      <Card title="Export transactions">
        <div className="form-grid">
          <label className="field-label">Transaction type<select value={exportKind} onChange={(event) => setExportKind(event.target.value)}><option value="">All transactions</option><option value="income">Income only</option><option value="expense">Expenses only</option></select></label>
          <label className="field-label">Month <span className="muted">(optional)</span><input type="month" value={exportMonth} min="0001-01" max="9999-12" onChange={(event) => { if (event.target.validity.valid) setExportMonth(event.target.value) }} /></label>
        </div>
        <div className="actions transfer-actions"><button className="button button-primary" disabled={downloads.busy} onClick={() => void downloads.run(exportCsv)}><Download size={16} /> Export CSV</button>
          <button className="button button-soft" disabled={downloads.busy} onClick={() => void downloads.run(() => downloadFile('/transactions/import/template', 'transaction-template.csv'))}>Download CSV template</button></div>
      </Card>
    </div>
    <Status error={downloads.error} />
    <Card title="Import transactions">
      <p className="muted transfer-copy">Preview transaction rows and duplicates before importing. Use the template for the required columns.</p>
      <div className="actions">
        <label className="field-label">CSV file<input type="file" accept=".csv,text/csv" disabled={uploads.busy} onChange={(event) => {
          setFile(event.target.files?.[0]); setPreview(undefined); setResult(undefined)
        }} /></label>
        <button className="button button-soft" disabled={!file || uploads.busy} onClick={() => void uploads.run(async () => {
          setPreview(undefined); setResult(undefined); const request = upload('preview')
          setPreview(await apiRequest<CsvPreview>(request.url, request.options))
        })}><FileUp size={16} /> Preview CSV</button>
      </div>
      <Status error={uploads.error} />
      {result && <p className="success" role="status">Imported {result.imported} transactions. Skipped {result.skipped} duplicates.</p>}
      {preview && !result && <>
        <p className="transfer-copy" role="status">{preview.ready_count} ready · {preview.duplicate_count} duplicate · {preview.invalid_count} invalid</p>
        <div className="table-scroll csv-preview"><table><thead><tr><th>Line</th><th>Description</th><th>Type</th><th>Category</th><th>Amount</th><th>Date</th><th>Status</th></tr></thead><tbody>
          {preview.rows.map(({ line, transaction, duplicate, issue }) => <tr key={line}><td>{line}</td><td>{transaction?.description ?? '—'}</td><td>{transaction?.kind ?? '—'}</td><td>{transaction?.category ?? '—'}</td>
            <td>{transaction ? formatMoney(transaction.amount_paise) : '—'}</td><td>{transaction ? dateLabel(transaction.date) : '—'}</td><td className={issue ? 'expense' : duplicate ? 'warning' : 'income'}>{issue ?? (duplicate ? 'Duplicate · skipped' : 'Ready')}</td></tr>)}
        </tbody></table></div>
        <div className="actions transfer-actions"><button className="button button-primary" disabled={uploads.busy || !preview.batch_id || !preview.ready_count} onClick={() => void uploads.run(async () => {
          const request = upload(`${preview.batch_id}/confirm`)
          setResult(await apiRequest(request.url, request.options))
        })}>Confirm import</button></div>
      </>}
    </Card>
  </>
}
