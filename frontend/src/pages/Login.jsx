import { useState } from 'react'
import * as api from '../api.js'
import DemoNotice from '../DemoNotice.jsx'

export default function Login({ onLogin }) {
  const [name, setName] = useState('')
  const [error, setError] = useState('')

  async function submit(event) {
    event.preventDefault()
    setError('')
    try {
      onLogin((await api.login(name)).name)
    } catch (problem) {
      setError(problem.message)
    }
  }

  return (
    <main>
      <DemoNotice />
      <h1>Scout</h1>
      <p>An AI recruiter that recommends and records. A person decides.</p>
      <form onSubmit={submit}>
        <label>
          Your name
          <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={80} />
        </label>
        <p className="hint">Your name is written in the record next to what you do. It is not verified.</p>
        {error && <p role="alert">{error}</p>}
        <button>Start</button>
      </form>
    </main>
  )
}
