// The few pieces every page shares.
import { useState } from 'react'

export const OUTCOMES = { met: 'Met', 'not met': 'Not met', unclear: 'Unclear' }
export const GROUPS = { met: 'All CV must-haves met', check: 'Needs checking', not_met: 'A must-have not met' }
export const cap = (text) => text && text[0].toUpperCase() + text.slice(1)
export const when = (time) => new Date(time).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })

/** A button that shows when it is working. */
export function Button({ busy, working = 'Working…', children, disabled, ...props }) {
  return (
    <button {...props} disabled={busy || disabled}>
      {busy && <span className="spin" aria-hidden="true" />}
      {busy ? working : children}
    </button>
  )
}

export const Problem = ({ children }) => (children ? <p role="alert">{children}</p> : null)

/** A button for one thing done on the server: it shows that it is working, and any problem right below it. */
export function Action({ run, working, children, ...props }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function click() {
    setBusy(true)
    setError('')
    try {
      await run()
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  return (
    <div className="action">
      <Button type="button" {...props} busy={busy} working={working} onClick={click}>{children}</Button>
      <Problem>{error}</Problem>
    </div>
  )
}

export function Copy({ text, children = 'Copy' }) {
  const [said, setSaid] = useState('')

  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setSaid('Copied.')
    } catch {
      setSaid('Could not copy. Select the text and copy it yourself.')
    }
  }

  return (
    <div className="action">
      <button type="button" className="quiet" onClick={copy}>{children}</button>
      {said && <span role="status">{said}</span>}
    </div>
  )
}

export const Outcome = ({ value }) => <span className={`outcome ${value.replace(' ', '-')}`}>{OUTCOMES[value]}</span>

/** One small block per rule, in the result's colour. The words are always next to it. */
export function Tally({ outcomes }) {
  return (
    <span className="tally" aria-hidden="true">
      {outcomes.map((outcome, index) => <span key={index} className={outcome.replace(' ', '-')} />)}
    </span>
  )
}
