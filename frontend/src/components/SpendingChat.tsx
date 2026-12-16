import { useRef, useState, type FormEvent } from 'react'
import { ApiError, askSpending } from '../services/api'
import { monthLabel } from '../utils'

type ChatTurn = { question: string; answer: string; month: string | null }
const prompts = ['How much did I spend this month?', 'Which category did I spend the most on this month?']

export function SpendingChat() {
  const [question, setQuestion] = useState('')
  const [turns, setTurns] = useState<ChatTurn[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [clarify, setClarify] = useState<string>()
  const inFlight = useRef(false)

  async function send(event?: FormEvent<HTMLFormElement>, value = question) {
    event?.preventDefault()
    const content = value.trim()
    if (!content || inFlight.current) return
    inFlight.current = true
    setBusy(true)
    setError('')
    try {
      const response = await askSpending(content, clarify)
      setTurns((existing) => [...existing, { question: content, answer: response.answer, month: response.month }])
      setClarify(response.clarification_needed ? (clarify ?? content) : undefined)
      setQuestion('')
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : 'I could not reach the assistant. Your dashboard is still available.')
    } finally {
      inFlight.current = false
      setBusy(false)
    }
  }

  return (
    <section className="card assistant-card" aria-labelledby="assistant-title">
      <div className="section-heading assistant-heading">
        <div className="assistant-title-wrap"><div className="assistant-icon">✳</div><div><span className="eyebrow">YOUR PERSONAL FINANCE ASSISTANT</span><h2 id="assistant-title">Ask My Spending</h2></div></div>
        <span className="privacy-pill"><span /> Uses your private data</span>
      </div>
      <div className="chat-body" aria-live="polite">
        {turns.length === 0 ? (
          <div className="chat-empty">
            <p>Ask a question about your spending and I’ll find the numbers for you.</p>
            <div className="prompt-suggestions">{prompts.map((prompt) => <button key={prompt} onClick={() => void send(undefined, prompt)} disabled={busy}>{prompt}<span>↗</span></button>)}</div>
          </div>
        ) : (
          <div className="chat-turns">{turns.map((turn, index) => (
            <div className="chat-turn" key={`${turn.question}-${index}`}>
              <div className="user-bubble">{turn.question}</div>
              <div className="assistant-response"><span className="assistant-mini-icon">₹</span><div><p>{turn.answer}</p>{turn.month && <small>Verified from {monthLabel(turn.month)} transactions</small>}</div></div>
            </div>
          ))}</div>
        )}
      </div>
      {error && <div role="alert" className="chat-error">{error}</div>}
      <form className="chat-input-row" onSubmit={(event) => void send(event)}>
        <input aria-label={clarify ? 'Reply to the assistant' : 'Ask a spending question'} value={question} onChange={(event) => setQuestion(event.target.value)} placeholder={clarify ? 'Type your reply…' : 'Ask about a month, category, or total…'} maxLength={500} disabled={busy} />
        <button type="submit" className="button button-primary chat-send" disabled={!question.trim() || busy}>{busy ? '…' : 'Ask'}<span aria-hidden="true">↗</span></button>
      </form>
      <p className="chat-footnote">Answers use totals calculated from your saved expenses.</p>
    </section>
  )
}
