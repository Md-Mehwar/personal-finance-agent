import { useState, type FormEvent } from 'react'
import { ApiError, login, register } from '../services/api'
import type { User } from '../types'

export function AuthPage({ onAuthenticated }: { onAuthenticated: (user: User) => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      const user = mode === 'register'
        ? await register({ name, email, password })
        : await login({ email, password })
      onAuthenticated(user)
    } catch (failure) {
      const message = failure instanceof ApiError && failure.status === 422
        ? 'Check the details and password length, then try again.'
        : failure instanceof Error ? failure.message : 'Please try again.'
      setError(message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="auth-shell">
      <section className="auth-story">
        <div className="brand-lockup"><span className="brand-mark" aria-hidden="true">₹</span><span>Personal Finance Agent</span></div>
        <div className="story-copy">
          <span className="eyebrow">YOUR MONEY, IN FOCUS</span>
          <h1>A calmer way to understand where it goes.</h1>
          <p>Keep your spending organized, spot the patterns, and make your next decision with confidence.</p>
        </div>
        <div className="story-note"><span className="note-dot" /> Private by design · Your data stays yours</div>
        <div className="decor-orbit orbit-one" /><div className="decor-orbit orbit-two" />
      </section>
      <section className="auth-panel">
        <div className="auth-panel-inner">
          <div className="mobile-brand brand-lockup"><span className="brand-mark" aria-hidden="true">₹</span><span>Personal Finance Agent</span></div>
          <div className="auth-heading">
            <span className="eyebrow">{mode === 'login' ? 'WELCOME BACK' : 'GET STARTED'}</span>
            <h2>{mode === 'login' ? 'Sign in to your account' : 'Create your account'}</h2>
            <p>{mode === 'login' ? 'Your spending overview is waiting.' : 'A clearer picture of your money starts here.'}</p>
          </div>
          <form className="auth-form" onSubmit={submit}>
            {mode === 'register' && (
              <label className="field-label">Full name
                <input autoComplete="name" value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Aanya Mehta" required maxLength={100} />
              </label>
            )}
            <label className="field-label">Email address
              <input type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" required />
            </label>
            <label className="field-label">Password
              <input type="password" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} value={password} onChange={(event) => setPassword(event.target.value)} placeholder={mode === 'login' ? 'Enter your password' : 'At least 10 characters'} required minLength={mode === 'register' ? 10 : 1} maxLength={128} />
              {mode === 'register' && <span className="field-hint">Use at least 10 characters.</span>}
            </label>
            {error && <div role="alert" className="form-error">{error}</div>}
            <button type="submit" className="button button-primary auth-submit" disabled={busy}>
              {busy ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}
              {!busy && <span aria-hidden="true">↗</span>}
            </button>
          </form>
          <p className="auth-switch">
            {mode === 'login' ? 'New here?' : 'Already have an account?'}{' '}
            <button disabled={busy} onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setError('') }}>
              {mode === 'login' ? 'Create an account' : 'Sign in'}
            </button>
          </p>
        </div>
      </section>
    </main>
  )
}
