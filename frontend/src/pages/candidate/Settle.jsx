import { useState } from 'react'
import { Button, Problem } from '../../ui.jsx'

/** The CV says one thing and the chat another: a person chooses which is right, and says why. */
export default function Settle({ onSave }) {
  const [outcome, setOutcome] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function save(event) {
    event.preventDefault()
    if (!outcome || !reason.trim()) return setError('Choose one and say why.')
    setBusy(true)
    setError('')
    try {
      await onSave(outcome, reason)
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  return (
    <form className="settle" onSubmit={save}>
      <fieldset>
        <legend className="unseen">Which is right?</legend>
        {[['met', 'It is met'], ['not met', 'It is not met']].map(([value, label]) => (
          <label className="choice" key={value}>
            <input type="radio" name="settle" checked={outcome === value} onChange={() => setOutcome(value)} /> {label}
          </label>
        ))}
      </fieldset>
      <label>
        Why
        <input value={reason} maxLength={2000} onChange={(e) => setReason(e.target.value)} />
      </label>
      <Problem>{error}</Problem>
      <Button busy={busy} working="Saving…">Settle it</Button>
    </form>
  )
}
