import { lazy, Suspense, useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthPage } from './components/AuthPage'
import { Layout } from './components/Layout'
import { SpendingChat } from './components/SpendingChat'
import { ThemeProvider } from './components/Theme'
import { PageHeader, Status } from './components/UI'
import { Budgets } from './pages/Budgets'
import { Goals } from './pages/Goals'
import { Recurring } from './pages/Recurring'
import { Transactions } from './pages/Transactions'
import { ApiError, bootstrapCsrf, getMe, logout } from './services/api'
import type { User } from './types'

const Dashboard = lazy(() => import('./pages/Dashboard'))
const Analytics = lazy(() => import('./pages/Analytics'))

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [timezone, setTimezone] = useState('Asia/Kolkata')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    bootstrapCsrf().then((zone) => { if (active) setTimezone(zone); return getMe() })
      .then((account) => { if (active) setUser(account) })
      .catch((failure: unknown) => { if (active && !(failure instanceof ApiError && failure.status === 401)) setError('Could not load your account. Reload to retry.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])

  async function signOut() {
    await logout()
    setUser(null)
    history.replaceState(null, '', '/')
  }

  return <ThemeProvider><BrowserRouter>
    {loading || error ? <main className="boot-screen"><Status loading={loading} error={error} /></main>
      : !user ? <AuthPage onAuthenticated={setUser} />
      : <Layout user={user} onLogout={signOut}>
        <Suspense fallback={<Status loading />}><Routes>
          <Route index element={<Dashboard user={user} timezone={timezone} />} />
          <Route path="transactions" element={<Transactions timezone={timezone} />} />
          <Route path="income" element={<Transactions key="income" timezone={timezone} incomeOnly />} />
          <Route path="budgets" element={<Budgets timezone={timezone} />} />
          <Route path="analytics" element={<Analytics timezone={timezone} />} />
          <Route path="goals" element={<Goals timezone={timezone} />} />
          <Route path="recurring" element={<Recurring timezone={timezone} />} />
          <Route path="assistant" element={<><PageHeader title="Spending assistant" detail="Ask about your recorded expenses for a specific month." /><SpendingChat /></>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes></Suspense>
      </Layout>}
  </BrowserRouter></ThemeProvider>
}
