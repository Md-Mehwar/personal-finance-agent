import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { X } from 'lucide-react'

export function PageHeader({ title, detail, actions }: { title: string; detail?: string; actions?: ReactNode }) {
  return <section className="page-heading"><div><h1>{title}</h1>{detail && <p>{detail}</p>}</div>{actions && <div className="actions">{actions}</div>}</section>
}

export function Card({ title, action, children, className = '' }: { title: string; action?: ReactNode; children: ReactNode; className?: string }) {
  const heading = useId()
  return <section className={`card ${className}`} aria-labelledby={heading}><header className="section-heading"><h2 id={heading}>{title}</h2>{action}</header>{children}</section>
}

export function Dialog({ title, onClose, children, className = '' }: { title: string; onClose: () => void; children: ReactNode; className?: string }) {
  const ref = useRef<HTMLDialogElement>(null)
  const heading = useId()
  useEffect(() => {
    const element = ref.current
    if (element && !element.open) element.showModal()
    return () => { if (element?.open) element.close() }
  }, [])
  return <dialog className={`dialog ${className}`} aria-labelledby={heading} ref={ref} onCancel={(event) => { event.preventDefault(); onClose() }}>
    <header className="section-heading"><h2 id={heading}>{title}</h2><button type="button" className="icon-button" aria-label="Close dialog" onClick={onClose}><X size={18} /></button></header>
    {children}
  </dialog>
}

export function useAction() {
  const locked = useRef(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function run(action: () => Promise<void>) {
    if (locked.current) return
    locked.current = true
    setBusy(true)
    setError('')
    try { await action() }
    catch (failure) { setError(failure instanceof Error ? failure.message : 'The request could not be completed.') }
    finally { locked.current = false; setBusy(false) }
  }
  return { busy, error, run }
}

export function Confirm({ title, detail, onClose, action }: { title: string; detail: string; onClose: () => void; action: () => Promise<void> }) {
  const { busy, error, run } = useAction()
  return <Dialog title={title} onClose={() => { if (!busy) onClose() }}>
    <p>{detail}</p>{error && <p className="error" role="alert">{error}</p>}
    <div className="actions dialog-actions"><button className="button button-soft" onClick={onClose} disabled={busy}>Cancel</button>
      <button className="button button-danger" onClick={() => void run(action)} disabled={busy}>Delete</button>
    </div>
  </Dialog>
}

export function MonthSelect({ value, onChange }: { value: string; onChange: (month: string) => void }) {
  return <label className="field-label month-picker">Month<input aria-label="Select month" type="month" min="0001-01" max="9999-12" value={value} onChange={(event) => { if (event.target.value && event.target.validity.valid) onChange(event.target.value) }} /></label>
}

export function Status({ loading, error }: { loading?: boolean; error?: string }) {
  return error ? <p className="error" role="alert">{error}</p> : loading ? <p className="muted" role="status">Loading…</p> : null
}

export function useRequestKey() {
  const pending = useRef<{ body: string; key: string } | null>(null)
  return {
    keyFor: (body: string) => {
      if (pending.current?.body !== body) pending.current = { body, key: crypto.randomUUID() }
      return pending.current.key
    },
    clear: () => { pending.current = null },
  }
}
