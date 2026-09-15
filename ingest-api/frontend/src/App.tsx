import { useState } from 'react'
import type { FormEvent } from 'react'
import Dashboard from './Dashboard'

function App() {
  const [loggedIn, setLoggedIn] = useState(false)
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)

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

  if (!loggedIn) {
    return (
      <main>
        <h1>beacond</h1>
        <form onSubmit={handleLogin}>
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoFocus
          />
          <button type="submit">Log in</button>
        </form>
        {error && <p role="alert">{error}</p>}
      </main>
    )
  }

  return (
    <main>
      <h1>beacond</h1>
      <button type="button" onClick={handleLogout}>
        Log out
      </button>
      <Dashboard onSessionExpired={() => setLoggedIn(false)} />
    </main>
  )
}

export default App
