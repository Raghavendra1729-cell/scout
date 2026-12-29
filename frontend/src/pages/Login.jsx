import { useState } from 'react'
import * as api from '../api.js'
import DemoNotice from '../DemoNotice.jsx'
import { Button, Problem } from '../ui.jsx'

export default function Login({ onLogin }) {
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      onLogin((await api.login(name)).name)
    } catch (problem) {
      setError(problem.message)
      setBusy(false)
    }
  }

  return (
    <>
      <DemoNotice />
      <main className="narrow">
        <h1>Scout</h1>
        <p>An AI recruiter that helps you go from a job description to an offer. It recommends and records. A person decides.</p>
        <form onSubmit={submit}>
          <label>
            Your name
            <input value={name} onChange={(e) => setName(e.target.value)} required maxLength={80} />
          </label>
          <p className="hint">Your name is written in the record next to what you do. It is not verified.</p>
          <Problem>{error}</Problem>
          <Button className="wide" busy={busy} working="Starting…">Start</Button>
        </form>
      </main>
    </>
  )
}
