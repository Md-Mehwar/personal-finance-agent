import { lazy, Suspense, useEffect, useState } from 'react'
import { BrowserRouter, Link, Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import { AuthPage } from './components/AuthPage'
import { Layout } from './components/Layout'
import { SpendingChat } from './components/SpendingChat'
import { ThemeProvider } from './components/Theme'
import { PageHeader, Status } from './components/UI'
import { Budgets } from './pages/Budgets'
import { Goals } from './pages/Goals'
import { Recurring } from './pages/Recurring'
import { Reports } from './pages/Reports'
import { Settings } from './pages/Settings'
import { useResource } from './services/resource'
import type { AccountSettings } from './types-finance'
import { currentAppDate } from './utils'
import { Transactions } from './pages/Transactions'
import { ApiError, bootstrapCsrf, getMe, logout } from './services/api'
import type { User } from './types'

const Dashboard = lazy(() => import('./pages/Dashboard'))
const Analytics = lazy(() => import('./pages/Analytics'))
const FinancialAssistant = lazy(() => import('./pages/FinancialAssistant'))

export default function App() {
  return <ThemeProvider><BrowserRouter><FinanceApp /></BrowserRouter></ThemeProvider>
}

function FinanceApp() {
  const navigate = useNavigate()
  const [user, setUser] = useState<User | null>(null)
  const [timezone, setTimezone] = useState('Asia/Kolkata')
  const [loading, setLoading] = useState(true)
  const [demo, setDemo] = useState(false)
  const [simulated, setSimulated] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    bootstrapCsrf().then(({ timezone, portfolio_demo, simulated_ai }) => {
      if (active) {
        setTimezone(timezone)
        setDemo(portfolio_demo)
        setSimulated(portfolio_demo && simulated_ai)
      }
      return getMe()
    })
      .then((account) => { if (active) setUser(account) })
      .catch((failure: unknown) => { if (active && !(failure instanceof ApiError && failure.status === 401)) setError('Could not load your account. Reload to retry.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])

  async function signOut() {
    try {
      await logout()
    } catch (failure) {
      if (!(failure instanceof ApiError && failure.status === 401)) throw failure
    }
    setUser(null)
    navigate('/', { replace: true })
  }

  if (loading || error) return <main className="boot-screen">
    {loading ? <p role="status">Connecting to the finance service. A cold start can take about a minute.</p>
      : <div><Status error={error} /><button className="button button-primary" onClick={() => location.reload()}>Retry</button></div>}
  </main>
  if (!user) return <AuthPage demo={demo} simulated={simulated} onAuthenticated={setUser} />
  return <PrivateWorkspace key={user.id} simulated={simulated} user={user} timezone={timezone} onProfile={setUser} onLogout={signOut} />
}

function PrivateWorkspace({ user, timezone, onProfile, onLogout, simulated }: {
  simulated: boolean
  user: User; timezone: string; onProfile: (user: User) => void; onLogout: () => Promise<void>
}) {
  const preferences = useResource<AccountSettings>('/settings')
  const now = new Date(`${currentAppDate(timezone).slice(0, 7)}-01T00:00:00Z`)
  if (preferences.data?.preferences.dashboard_period === 'previous') now.setUTCMonth(now.getUTCMonth() - 1)
  const initialMonth = now.toISOString().slice(0, 7)
  return <Layout user={user} onLogout={onLogout}>
    {simulated && <p className="agent-privacy">Portfolio demo · AI responses are simulated. Financial calculations and approvals use your sample records.</p>}
    <Suspense fallback={<Status loading />}><Routes>
      <Route index element={preferences.loading ? <Status loading /> : <Dashboard key={initialMonth} user={user} timezone={timezone} initialMonth={initialMonth} sampleAvailable={preferences.data?.sample_available} onSample={preferences.refresh} />} />
      <Route path="transactions" element={<Transactions timezone={timezone} />} />
      <Route path="income" element={<Transactions key="income" timezone={timezone} incomeOnly />} />
      <Route path="budgets" element={<Budgets timezone={timezone} />} />
      <Route path="analytics" element={<Analytics timezone={timezone} />} />
      <Route path="goals" element={<Goals timezone={timezone} />} />
      <Route path="recurring" element={<Recurring timezone={timezone} />} />
      <Route path="reports" element={<Reports timezone={timezone} />} />
      <Route path="assistant" element={<><PageHeader title="Spending assistant" detail="Ask about your recorded expenses for a specific month."
        actions={<Link className="button button-soft" to="/agent">Open financial assistant</Link>} /><SpendingChat /></>} />
      <Route path="agent" element={<FinancialAssistant />} />
      <Route path="settings" element={preferences.data
        ? <Settings settings={preferences.data} onProfile={onProfile} refresh={preferences.refresh} onLogout={onLogout} />
        : <Status loading={preferences.loading} error={preferences.error} />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes></Suspense>
  </Layout>
}
