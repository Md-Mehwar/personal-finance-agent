import { lazy, Suspense, useEffect, useState } from 'react'
import { ApiError, bootstrapCsrf, getMe, logout } from './services/api'
import type { User } from './types'
import { AuthPage } from './components/AuthPage'

const Dashboard = lazy(() => import('./pages/Dashboard'))

function LoadingOverview() {
  return (
    <main className="boot-screen" role="status">
      <div className="brand-mark">₹</div>
      <p>Preparing your spending overview…</p>
    </main>
  )
}

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [booting, setBooting] = useState(true)
  const [serviceError, setServiceError] = useState('')
  const [timezone, setTimezone] = useState('Asia/Kolkata')

  useEffect(() => {
    let active = true
    void (async () => {
      try {
        const appTimezone = await bootstrapCsrf()
        if (active) setTimezone(appTimezone)
        const current = await getMe()
        if (active) setUser(current)
      } catch (error) {
        if (active && !(error instanceof ApiError && error.status === 401)) {
          setServiceError(error instanceof Error ? error.message : 'Could not connect to the service.')
        }
      } finally {
        if (active) setBooting(false)
      }
    })()
    return () => {
      active = false
    }
  }, [])

  async function handleLogout() {
    try {
      await logout()
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 401)) throw error
    }
    setUser(null)
  }

  if (booting) return <LoadingOverview />

  if (serviceError) {
    return (
      <main className="boot-screen">
        <div className="brand-mark">₹</div>
        <h1>Finance service unavailable</h1>
        <p>{serviceError}</p>
        <button className="button button-primary" onClick={() => window.location.reload()}>Try again</button>
      </main>
    )
  }

  return user ? (
    <Suspense fallback={<LoadingOverview />}>
      <Dashboard user={user} timezone={timezone} onLogout={handleLogout} />
    </Suspense>
  ) : (
    <AuthPage onAuthenticated={setUser} />
  )
}
