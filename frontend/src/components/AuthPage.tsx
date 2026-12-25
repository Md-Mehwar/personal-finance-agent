import { Brand } from './Layout'
import { PrivacyNotice } from './PrivacyNotice'
import { ThemeSelect } from './Theme'
import { useEffect, useState, type FormEvent } from 'react'
import { ApiError, login, register } from '../services/api'
import type { User } from '../types'

export function AuthPage({ onAuthenticated, demo, simulated }: {
  onAuthenticated: (user: User) => void; demo: boolean; simulated: boolean
}) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  useEffect(() => {
    document.title = (mode === 'login' ? 'Sign in' : 'Create account') + ' · Personal Finance Agent'
  }, [mode])
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const confirmed = new FormData(event.currentTarget).has('demo_confirmed')
    setError('')
    setBusy(true)
    try {
      const user = mode === 'register'
        ? await register({ name, email, password, demo_confirmed: confirmed })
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
        <Brand />
        <div className="story-copy">
          <h1>A calmer way to understand where it goes.</h1>
          <p>Explore an Agentic AI financial assistant that analyses spending, plans savings and proposes changes for your approval.</p>
        </div>
        <p className="story-note">Personal finance in Indian rupees · <a href="https://github.com/Md-Mehwar/personal-finance-agent" target="_blank" rel="noreferrer">View on GitHub</a></p>
      </section>
      <section className="auth-panel">
        <div className="auth-panel-inner">
          <div className="auth-tools"><div className="mobile-brand"><Brand /></div><ThemeSelect /></div>
          <div className="auth-heading">
            <h2>{mode === 'login' ? 'Sign in to your account' : 'Create your account'}</h2>
            <p>{mode === 'login' ? 'Your spending overview is waiting.' : 'A clearer picture of your money starts here.'}</p>
          </div>
          {demo && <p className="demo-notice">Portfolio demo. Use a fictional name, email and financial records with a unique password. {simulated && 'AI responses are simulated. No data is sent to Gemini.'}</p>}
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
            {demo && mode === 'register' && <label className="check"><input type="checkbox" name="demo_confirmed" required />I’m 18 or older and will use only synthetic data.</label>}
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
          <details className="privacy-notice"><summary>Privacy and data use</summary><PrivacyNotice /></details>
        </div>
      </section>
    </main>
  )
}
