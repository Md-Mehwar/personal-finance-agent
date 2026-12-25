import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowUp, Check, ChevronDown, Download, History, MessageSquare, Plus, Settings2, Sparkles } from 'lucide-react'
import { Dialog, PageHeader, Status } from '../components/UI'
import { apiRequest, downloadFile } from '../services/api'
import { useResource } from '../services/resource'
import type { Activity, AgentData, AgentPreferences, AgentValue, Conversation, ConversationDetail, Proposal, ResultBlock, ToolEvent } from '../types-agent'
import { formatMoney } from '../utils'

const prompts = ['Analyse my monthly spending', 'Create a budget based on my last three months', 'Check my upcoming payments', 'Compare my last three months', 'Generate a financial report for the previous quarter', 'I want to save ₹60,000 for a laptop in six months']

function label(value: string) {
  return value.replace(/_paise$/, '').replaceAll('_', ' ').replace(/^./, (first) => first.toUpperCase())
}

function timestamp(value: string) {
  return new Date(value.endsWith('Z') || /[+-]\d{2}:\d{2}$/.test(value) ? value : value + 'Z')
}

function dateTime(value: string) {
  return timestamp(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

function safeMarkdown(text: string) {
  return text.split('\n').filter(Boolean).map((line, index) => <p key={index}>
    {line.replace(/^[-*] /, '• ').split(/(\*\*[^*]+\*\*)/).map((part, partIndex) =>
      part.startsWith('**') && part.endsWith('**')
        ? <strong key={partIndex}>{part.slice(2, -2)}</strong>
        : part)}
  </p>)
}

function isData(value: AgentValue | undefined): value is AgentData {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value))
}

function visibleFields(data: AgentData) {
  return Object.entries(data).filter(([name]) => !['ref', 'record_id', 'report_path', 'check_budget'].includes(name))
}

function scalar(name: string, value: AgentValue) {
  if (value === null) return 'Unavailable'
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (typeof value === 'number' && name.endsWith('_paise')) return formatMoney(value)
  if (typeof value === 'number' && (name.endsWith('_percent') || name.endsWith('_rate'))) return value + '%'
  return String(value)
}

function ResultData({ data, amounts = false }: { data: AgentData; amounts?: boolean }) {
  return <dl className="agent-fields">{visibleFields(data).map(([name, value]) => {
    if (Array.isArray(value) && value.some(isData)) {
      const rows = value.filter(isData)
      const columns = [...new Set(rows.flatMap((row) => visibleFields(row).filter(([, field]) => !isData(field) && !Array.isArray(field)).map(([key]) => key)))]
      return <div key={name} className="agent-nested"><dt>{label(name)}</dt><dd><div className="agent-table">
        <table><thead><tr>{columns.map((column) => <th scope="col" key={column}>{label(column)}</th>)}</tr></thead>
          <tbody>{rows.map((row, index) => <tr key={index}>{columns.map((column) => <td key={column}>{scalar(column, row[column] ?? null)}</td>)}</tr>)}</tbody>
        </table>
      </div></dd></div>
    }
    return <div key={name} className={isData(value) ? 'agent-nested' : ''}><dt>{label(name)}</dt><dd>
      {isData(value) ? <ResultData data={value} amounts={amounts || name.endsWith('_paise')} />
        : Array.isArray(value) ? value.map((item) => scalar(name, item)).join(', ') || 'None'
          : scalar(amounts ? name + '_paise' : name, value)}
    </dd></div>
  })}</dl>
}

function ToolList({ events }: { events: ToolEvent[] }) {
  return <ul className="agent-tools">{events.map((event, index) =>
    <li key={index}><span>{event.label}</span><small>{label(event.status)}</small></li>)}</ul>
}

function Block({ block }: { block: ResultBlock }) {
  const [error, setError] = useState('')
  const path = block.data.report_path
  const validReport = typeof path === 'string' && /^\/api\/reports\/pdf\?period=custom&start=\d{4}-\d{2}-\d{2}&end=\d{4}-\d{2}-\d{2}$/.test(path)
  const rows = Array.isArray(block.data.rows) && block.title === 'Monthly trend' ? block.data.rows.filter(isData) : []
  const peak = Math.max(1, ...rows.map((row) => Number(row.expense_paise) || 0))
  return <section className="agent-block"><h3>{block.title}</h3>
    {rows.length > 0 && <div className="agent-bars" aria-label="Monthly expense chart">{rows.map((row, index) =>
      <div key={index}><span>{String(row.month)}</span><meter min={0} max={peak} value={Number(row.expense_paise) || 0} aria-label={String(row.month)} /></div>)}</div>}
    <ResultData data={block.data} />
    {validReport && <button className="button button-soft" onClick={() => {
      setError('')
      void downloadFile(path.slice(4), 'financial-report.pdf').catch((failure: Error) => setError(failure.message))
    }}><Download size={17} />Download PDF</button>}
    <Status error={error} />
  </section>
}

function ApprovalCard({ proposal, onDecision }: { proposal: Proposal; onDecision: (proposal: Proposal) => void }) {
  const [confirm, setConfirm] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const destructive = proposal.preview.some((action) => action.destructive)
  const ledgerChange = Object.entries(proposal.ledger_change ?? {})
  const status = proposal.status === 'pending' && timestamp(proposal.expires_at).getTime() <= Date.now() ? 'expired' : proposal.status

  async function decide(decision: 'approve' | 'reject') {
    setSubmitting(true)
    setError('')
    try {
      const result = await apiRequest<Proposal>('/agent/approvals/' + proposal.id + '/decision', {
        method: 'POST', body: JSON.stringify({ decision, confirm_destructive: confirm }),
      })
      onDecision(result)
      if (result.status === 'completed') window.dispatchEvent(new Event('pfa:financial-change'))
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not save your decision.')
    } finally {
      setSubmitting(false)
    }
  }
  return <section className="agent-approval" aria-label="Financial decision">
    <div className="agent-section-heading"><h3>Proposed changes</h3><span className="agent-state">{label(status)}</span></div>
    {status === 'pending' && <small>Expires {dateTime(proposal.expires_at)}</small>}
    {ledgerChange.length > 0 && <ResultData data={Object.fromEntries(
      ledgerChange.map(([name, amount]) => ['net_change_in_' + name, amount]),
    )} />}
    {proposal.preview.map((item, index) => <section className="agent-action" key={index}>
      <h4>{label(item.action)}</h4>
      {item.before && <><small>{item.destructive ? 'Record to delete' : 'Current record'}</small><ResultData data={item.before} /></>}
      {item.after && <><small>Proposed values</small><ResultData data={item.after} /></>}
    </section>)}
    {status === 'pending' && <>
      {destructive && <label className="agent-check"><input type="checkbox" checked={confirm} onChange={(e) => setConfirm(e.target.checked)} />I confirm the listed deletions.</label>}
      <div className="agent-actions">
        <button className={destructive ? 'button button-danger' : 'button button-primary'} disabled={submitting || (destructive && !confirm)} onClick={() => void decide('approve')}><Check size={16} />Approve</button>
        <button className="button button-soft" disabled={submitting} onClick={() => void decide('reject')}>Reject</button>
      </div>
    </>}
    {typeof proposal.result?.message === 'string' && <p>{proposal.result.message}</p>}
    {Array.isArray(proposal.result?.budgets) && proposal.result.budgets.length > 0 &&
      <ResultData data={{ updated_budgets: proposal.result.budgets }} />}
    {Array.isArray(proposal.result?.monthly_totals) && proposal.result.monthly_totals.length > 0 &&
      <ResultData data={{ updated_totals: proposal.result.monthly_totals }} />}
    <Status error={error} />
  </section>
}

function Thread({ id, enabled, onUpdate }: { id: string; enabled: boolean; onUpdate: () => void }) {
  const path = '/agent/conversations/' + id
  const thread = useResource<ConversationDetail>(path)
  const [draft, setDraft] = useState('')
  const [working, setWorking] = useState<{ id: string; text: string; controller: AbortController }>()
  const [activity, setActivity] = useState<ToolEvent[]>([])
  const [localDecisions, setLocalDecisions] = useState<Record<string, Proposal>>({})
  const [error, setError] = useState('')
  const [older, setOlder] = useState<ConversationDetail[]>([])
  const [loadingOlder, setLoadingOlder] = useState(false)
  const bottom = useRef<HTMLDivElement>(null)
  const pending = useRef<typeof working>(undefined)

  useEffect(() => {
    if (!working) return
    let active = true
    const timer = window.setInterval(() => {
      void apiRequest<ConversationDetail>(path).then(
        (data) => { if (active) setActivity(data.activity) }, () => undefined,
      )
    }, 700)
    return () => { active = false; window.clearInterval(timer) }
  }, [path, working])

  useEffect(() => {
    if (working) bottom.current?.scrollIntoView({ block: 'nearest' })
  }, [working, activity])

  useEffect(() => () => {
    pending.current?.controller.abort()
  }, [])

  async function send(text: string) {
    if (!text.trim() || pending.current || !enabled) return
    const request = { id: crypto.randomUUID(), text: text.trim(), controller: new AbortController() }
    pending.current = request
    setWorking(request)
    setError('')
    setActivity([])
    try {
      await apiRequest(path + '/messages', {
        method: 'POST', signal: request.controller.signal, body: JSON.stringify({ text: request.text, run_id: request.id }),
      })
      setDraft('')
      onUpdate()
    } catch (failure) {
      if (!request.controller.signal.aborted) {
        setError(failure instanceof Error ? failure.message : 'The assistant could not complete the request.')
        setDraft(request.text)
      }
    } finally {
      if (pending.current === request) {
        pending.current = undefined
        setWorking(undefined)
        thread.refresh()
      }
    }
  }

  async function stop() {
    const request = pending.current
    if (!request) return
    try {
      await apiRequest(path + '/cancel', { method: 'POST', body: JSON.stringify({ run_id: request.id }) })
      request.controller.abort()
      setDraft(request.text)
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not cancel this request.')
    }
  }

  const messages = [...older.flatMap((page) => page.messages), ...(thread.data?.messages ?? [])]
  const decisions = Object.fromEntries([...older.flatMap((page) => page.approvals), ...(thread.data?.approvals ?? [])]
    .map((item) => [item.id, localDecisions[item.id] ?? item]))
  const hasOlder = older[0]?.older_messages ?? thread.data?.older_messages
  async function loadEarlier() {
    if (!messages[0]) return
    setLoadingOlder(true)
    try {
      const page = await apiRequest<ConversationDetail>(path + '?before=' + messages[0].id)
      setOlder((previous) => [page, ...previous])
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not load earlier messages.')
    } finally { setLoadingOlder(false) }
  }

  return <div className="agent-thread">
    <Status error={thread.error} loading={thread.loading} />
    <div className="agent-messages" aria-label="Conversation history">
      {hasOlder && <button className="button button-soft" disabled={loadingOlder} onClick={() => void loadEarlier()}><ChevronDown size={16} />Earlier messages</button>}
      {thread.data && messages.length === 0 && !working && <div className="agent-empty"><Sparkles size={27} aria-hidden="true" />
        <h2>What would you like to work on?</h2>
        <div className="agent-examples">{prompts.map((prompt) => <button className="button button-soft" key={prompt} disabled={!enabled} onClick={() => void send(prompt)}>{prompt}</button>)}</div>
      </div>}
      {messages.map((message) => {
        const proposal = message.details.approval_id ? decisions[message.details.approval_id] : undefined
        return <article key={message.id} className={'agent-message agent-' + message.role} aria-label={message.role === 'user' ? 'Your message' : 'Assistant message'}>
          {safeMarkdown(message.text)}
          {message.details.events?.length ? <details className="agent-trace"><summary>Tool activity</summary><ToolList events={message.details.events} /></details> : null}
          {message.details.blocks?.map((block, index) => <Block key={index} block={block} />)}
          {proposal && message.role === 'assistant' && <ApprovalCard proposal={proposal} onDecision={(result) => {
            setLocalDecisions((previous) => ({ ...previous, [result.id]: result }))
            thread.refresh()
          }} />}
        </article>
      })}
      {working && <><article className="agent-message agent-user"><p>{working.text}</p></article>
        <div className="agent-progress" role="status"><span className="agent-loading" />{activity.length ? 'Working through your request' : 'Waiting for the assistant'}
          {activity.length > 0 && <ToolList events={activity} />}
        </div></>}
      <div ref={bottom} />
    </div>
    <Status error={error} />
    <form className="agent-composer" onSubmit={(event: FormEvent) => { event.preventDefault(); void send(draft) }}>
      <label className="sr-only" htmlFor="agent-prompt">Message the financial assistant</label>
      <textarea id="agent-prompt" value={draft} maxLength={1600} rows={2} placeholder="Ask about your finances or propose a change"
        onChange={(event) => setDraft(event.target.value)} disabled={!enabled || Boolean(working)} />
      {working ? <button className="button button-soft" type="button" onClick={() => void stop()}>Cancel</button>
        : <button className="button button-primary" type="submit" disabled={!draft.trim() || !enabled}><ArrowUp size={18} />{error ? 'Retry' : 'Send'}</button>}
    </form>
  </div>
}

export default function FinancialAssistant() {
  const conversations = useResource<Conversation[]>('/agent/conversations')
  const preferences = useResource<AgentPreferences>('/agent/preferences')
  const activity = useResource<Activity[]>('/agent/activity')
  const [selected, select] = useState<string>()
  const [dialog, setDialog] = useState<'settings' | 'activity' | 'rename' | 'delete'>()
  const [title, setTitle] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const current = conversations.data?.find((item) => item.id === selected)
  const prefs = preferences.data
  const enabled = Boolean(prefs?.enabled && prefs.available)

  async function manage(operation: 'create' | 'rename' | 'delete') {
    setBusy(true)
    setError('')
    try {
      const path = '/agent/conversations' + (operation === 'create' ? '' : '/' + selected)
      const result = await apiRequest<Conversation>(path, {
        method: operation === 'create' ? 'POST' : operation === 'rename' ? 'PATCH' : 'DELETE',
        body: operation === 'delete' ? undefined : JSON.stringify({ title: operation === 'create' ? 'New conversation' : title }),
      })
      select(operation === 'delete' ? undefined : result.id)
      setDialog(undefined)
      conversations.refresh()
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not update the conversation.')
    } finally { setBusy(false) }
  }

  async function savePreferences(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setError('')
    try {
      await apiRequest('/agent/preferences', {
        method: 'PUT', body: JSON.stringify({
          enabled: fields.get('enabled') === 'on', external_consent: fields.has('external_consent'),
          timezone: fields.get('timezone'), priority: fields.get('priority'),
        }),
      })
      preferences.refresh()
      setDialog(undefined)
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Could not update assistant settings.')
    }
  }

  return <>
    <PageHeader title="Financial assistant" detail="Review proposed changes before approval. Forecasts and recommendations are informational estimates." actions={<div className="agent-actions">
      <button className="button button-soft" onClick={() => { setError(''); activity.refresh(); setDialog('activity') }}><History size={17} />Activity</button>
      <button className="button button-soft" onClick={() => { setError(''); setDialog('settings') }}><Settings2 size={17} />AI settings</button>
    </div>} />
    {prefs?.simulated && <p className="agent-privacy">Simulated assistant. It follows predefined prompts and uses your account’s records for calculations. Try a suggested prompt to see how approvals work.</p>}
    {prefs?.external_provider && <p className="agent-privacy">External AI processes prompts, expense descriptions and selected financial results. Use only synthetic data. <a href="https://aistudio.google.com/docs/terms" target="_blank" rel="noreferrer">Review Google’s free and paid data policies</a>.</p>}
    {prefs && !enabled && <p className="agent-privacy">{prefs.available ? 'Enable the assistant in AI settings to send a message.' : 'The financial assistant is unavailable with the current server settings.'}</p>}
    <Status error={dialog ? undefined : error || preferences.error} />
    <div className="agent-workspace">
      <aside className="agent-sidebar" aria-label="Conversations">
        <div className="agent-section-heading"><h2>Conversations</h2><button className="button button-soft" disabled={busy} onClick={() => void manage('create')}><Plus size={16} />New</button></div>
        <Status error={conversations.error} loading={conversations.loading} />
        <nav className="agent-conversations" aria-label="Saved conversations">
          {conversations.data?.map((item) => <button key={item.id} type="button" aria-current={selected === item.id ? 'page' : undefined}
            onClick={() => { select(item.id); setError('') }}><MessageSquare size={16} /><span>{item.title}</span></button>)}
        </nav>
        {selected && <div className="agent-actions">
          <button className="text-button" onClick={() => { setTitle(current?.title ?? 'New conversation'); setError(''); setDialog('rename') }}>Rename</button>
          <button className="text-button expense" onClick={() => { setError(''); setDialog('delete') }}>Delete</button>
        </div>}
      </aside>
      {selected ? <Thread key={selected} id={selected} enabled={enabled} onUpdate={conversations.refresh} />
        : <div className="agent-empty"><Sparkles size={33} aria-hidden="true" /><h2>Start a conversation</h2>
          <p>Ask a question or open a saved conversation.</p>
          <button className="button button-primary" disabled={busy} onClick={() => void manage('create')}><Plus size={18} />New conversation</button>
        </div>}
    </div>
    {dialog === 'settings' && <Dialog title="Assistant settings" onClose={() => setDialog(undefined)}>
      {prefs && <form className="agent-settings" onSubmit={(event) => void savePreferences(event)}>
        <label className="agent-check"><input name="enabled" type="checkbox" defaultChecked={prefs.enabled} />Enable the financial assistant</label>
        {prefs.external_provider && <>
          <p className="muted">This setting covers the assistant, spending chat and category suggestions. Google may use free-tier prompts and results to improve its products. Use synthetic data only.</p>
          <label className="agent-check"><input type="checkbox" name="external_consent" defaultChecked={prefs.enabled} />I consent to sending sample prompts and selected financial information to the configured AI provider.</label>
        </>}
        <label className="field-label">Timezone<input name="timezone" defaultValue={prefs.timezone} required maxLength={64} /></label>
        <label className="field-label">Planning priority<select name="priority" defaultValue={prefs.priority}>
          <option value="balanced">Balanced</option><option value="reduce_spending">Reduce spending</option><option value="build_savings">Build savings</option>
        </select></label>
        <Status error={error} />
        <div className="agent-actions"><button className="button button-primary">Save AI settings</button>
          <button className="button button-soft" type="button" onClick={() => {
            void apiRequest('/agent/preferences', { method: 'DELETE' }).then(() => {
              preferences.refresh(); setDialog(undefined)
            }, (failure: Error) => setError(failure.message))
          }}>Reset preferences</button></div>
      </form>}
    </Dialog>}
    {dialog === 'activity' && <Dialog title="Assistant activity" onClose={() => setDialog(undefined)}>
      <Status error={activity.error} loading={activity.loading} />
      {activity.data?.length === 0 && <p className="muted">No activity yet.</p>}
      <div className="agent-audit">{activity.data?.map((item) => <section key={item.id} className="agent-block">
        <div className="agent-section-heading"><button className="text-button" onClick={() => { select(item.conversation_id); setDialog(undefined) }}>{item.title}</button><span className="agent-state">{label(item.status)}</span></div>
        <small>{dateTime(item.timestamp)}</small>{item.events.length > 0 && <ToolList events={item.events} />}
      </section>)}</div>
    </Dialog>}
    {dialog === 'rename' && <Dialog title="Rename conversation" onClose={() => setDialog(undefined)}>
      <form className="agent-settings" onSubmit={(event) => { event.preventDefault(); void manage('rename') }}>
        <label className="field-label">Title<input required maxLength={100} value={title} onChange={(event) => setTitle(event.target.value)} /></label>
        <Status error={error} /><button className="button button-primary" disabled={busy}>Save title</button>
      </form>
    </Dialog>}
    {dialog === 'delete' && <Dialog title="Delete conversation?" onClose={() => setDialog(undefined)}>
      <p>This removes its stored messages and proposals. Financial records are kept.</p><Status error={error} />
      <button className="button button-danger" disabled={busy} onClick={() => void manage('delete')}>Delete conversation</button>
    </Dialog>}
  </>
}
