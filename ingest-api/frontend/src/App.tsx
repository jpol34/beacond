import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import History from './History'
import Dashboard from './Dashboard'
import './App.css'

type Tab = 'dashboard' | 'history'

function App() {
  // Starts unknown (not just "logged out") so a page load with a still-valid
  // 30-day session cookie doesn't flash the login screen while /ui/session
  // is in flight.
  const [loggedIn, setLoggedIn] = useState<boolean | null>(null)
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>('dashboard')

  useEffect(() => {
    let cancelled = false
    async function checkSession() {
      const response = await fetch('/ui/session', { credentials: 'same-origin' })
      if (!cancelled) setLoggedIn(response.ok)
    }
    checkSession()
    return () => {
      cancelled = true
    }
  }, [])

  async function handleLogin(event: FormEvent) {
    event.preventDefault()
    setError(null)
    const response = await fetch('/ui/login', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify({ password }),
    })
    if (response.ok) {
      setLoggedIn(true)
      setPassword('')
    } else {
      setError('Incorrect password.')
    }
  }

  async function handleLogout() {
    await fetch('/ui/logout', { method: 'POST', credentials: 'same-origin' })
    setLoggedIn(false)
  }

  if (loggedIn === null) {
    return <main className="login-screen" aria-busy="true" />
  }

  if (!loggedIn) {
    return (
      <main className="login-screen">
        <div className="login-panel">
          <h1 className="login-wordmark">beacond</h1>
          <form className="login-form" onSubmit={handleLogin}>
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoFocus
            />
            <button className="login-submit" type="submit">
              Log in
            </button>
          </form>
          {error && (
            <p className="login-error" role="alert">
              {error}
            </p>
          )}
        </div>
      </main>
    )
  }

  return (
    <div className="app-shell">
      <header className="app-header">
        <h1 className="app-wordmark">beacond</h1>
        <nav className="app-tabs">
          <button
            type="button"
            className="app-tab"
            aria-pressed={tab === 'dashboard'}
            onClick={() => setTab('dashboard')}
          >
            Dashboard
          </button>
          <button
            type="button"
            className="app-tab"
            aria-pressed={tab === 'history'}
            onClick={() => setTab('history')}
          >
            History
          </button>
        </nav>
        <button type="button" className="app-logout" onClick={handleLogout}>
          Log out
        </button>
      </header>
      <main className="app-content">
        {tab === 'dashboard' && <Dashboard onSessionExpired={() => setLoggedIn(false)} />}
        {tab === 'history' && <History />}
      </main>
    </div>
  )
}

export default App
