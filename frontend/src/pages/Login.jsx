import { useState } from 'react'
import * as api from '../api.js'
import DemoNotice from '../DemoNotice.jsx'
import { Button, Problem } from '../ui.jsx'
import Example from './Example.jsx'

/** The first page: what Scout does in one look, then a name to start. */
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
    <main className="first">
      <div className="first-words">
        <p className="wordmark">Scout</p>
        <h1>The AI marks the CV. You decide.</h1>
        <p>Scout checks every CV against your rules and shows the line behind each result. It asks the candidate what is missing, and drafts the letter.</p>
      </div>
      <Example />
      <form className="first-name" onSubmit={submit}>
        <label>
          Your name
          <input value={name} autoComplete="name" onChange={(e) => setName(e.target.value)} required maxLength={80} />
        </label>
        <Button busy={busy} working="Starting…">Start</Button>
        <p>Your name is written in the record next to what you do. It is not verified.</p>
        <Problem>{error}</Problem>
        <DemoNotice />
      </form>
    </main>
  )
}
