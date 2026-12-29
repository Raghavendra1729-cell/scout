import { useState } from 'react'
import * as api from '../api.js'

export default function Login({ onLogin }) {
  const [name, setName] = useState('')
  const [passcode, setPasscode] = useState('')
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    setError('')
    try {
      onLogin((await api.login(passcode, name)).name)
    } catch (problem) {
      setError(problem.message)
    }
  }

  return (
    <main>
      <h1>Scout</h1>
      <p>An AI recruiter that recommends and records. A person decides.</p>
      <form onSubmit={submit}>
        <label>
          Your name
          <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={80} />
        </label>
        <label>
          Passcode
          <input type="password" value={passcode} onChange={(e) => setPasscode(e.target.value)} required />
        </label>
        <p className="hint">Your name is written in the record next to what you do. It is not verified.</p>
        {error && <p role="alert">{error}</p>}
        <button>Log in</button>
      </form>
    </main>
  )
}
