import { useEffect, useRef, useState } from 'react'
import { Button, Problem, SUGGESTED, when } from '../../ui.jsx'

const CHOICES = [['yes', 'Yes'], ['no', 'No']]

/** Always at the bottom. Yes or No opens the box for the reason: a decision is never saved without one. */
export default function DecisionBar({ candidate, focus, onSave }) {
  const [choice, setChoice] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [warning, setWarning] = useState('')
  const yes = useRef(null)
  const box = useRef(null)
  const [current] = candidate.decisions ?? []
  const unasked = (candidate.to_ask ?? []).filter((item) => item.kind === 'must').map((item) => item.rule.replace(/\.$/, ''))

  // Deciding against the evidence is allowed, but never by accident.
  const failed = (candidate.results ?? []).some((result) => result.kind === 'must' && result.outcome === 'not met')
  const { suggestion } = candidate
  let against = ''
  if (choice === 'yes' && suggestion && suggestion.choice !== 'offer') against = suggestion.why
  else if (choice === 'yes' && failed) against = 'A must-have is not met.'
  else if (choice === 'no' && suggestion?.choice === 'offer') against = suggestion.why
  else if (choice === 'no' && suggestion?.choice === 'check' && failed) against = suggestion.why // a reason to do with religion, health or family

  useEffect(() => { if (focus) yes.current?.focus() }, [focus])
  useEffect(() => { if (choice) box.current?.focus() }, [choice])

  function close() {
    setChoice('')
    setReason('')
    setWarning('')
    setError('')
  }

  async function save(event, keep = false) {
    event.preventDefault()
    if (!reason.trim()) return setError('Write the reason for your decision.')
    setBusy(true)
    setError('')
    try {
      const found = await onSave(choice, reason, keep)
      if (found) setWarning(found)
      else close()
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  return (
    <section className="decide" aria-label="Decision">
      {choice && (
        <form onSubmit={save} onKeyDown={(e) => e.key === 'Escape' && !busy && close()}>
          <label>
            Why {choice}? Your name and this reason are kept in the record.
            <textarea ref={box} rows="2" maxLength={2000} disabled={busy} value={reason} onChange={(e) => { setReason(e.target.value); setWarning('') }} />
          </label>
          {against && <p className="note"><strong>{suggestion ? `Scout suggests: ${SUGGESTED[suggestion.choice][0].toLowerCase()}.` : 'Look at this first.'}</strong> {against} You can still decide {choice}: say why, for the record.</p>}
          {!current && !suggestion && unasked.length > 0 && <p className="note">Not asked yet: {unasked.join('; ')}. You can invite them to chat first, or decide anyway.</p>}
          {warning && (
            <div className="note">
              <p><strong>This reason may be unfair, so it is not saved yet.</strong> {warning}</p>
              <p>Change it above, or keep it. Either way the warning stays in the record.</p>
            </div>
          )}
          <Problem>{error}</Problem>
          <div className="buttons">
            {warning ? <Button type="button" busy={busy} working="Saving…" onClick={(e) => save(e, true)}>Keep this reason and save</Button>
              : <Button busy={busy} working="Checking the reason…">Save {choice}</Button>}
            <button type="button" className="quiet" disabled={busy} onClick={close}>Cancel</button>
          </div>
        </form>
      )}
      <div className="decide-row">
        <p>
          {current ? (
            <>
              <strong>{current.choice === 'yes' ? 'Yes' : 'No'}, decided by {current.decided_by}</strong>
              <span className="decide-more"> on {when(current.decided_at)}, rules version {current.version}. {current.reason}</span>
            </>
          ) : (
            <>
              <strong>Should {candidate.name || 'this person'} go ahead?</strong>
              {candidate.suggestion && <span className="decide-more"> Scout suggests: {SUGGESTED[candidate.suggestion.choice][0].toLowerCase()}. You decide.</span>}
            </>
          )}
        </p>
        <div className="yes-no">
          {CHOICES.map(([value, label]) => (
            <button type="button" key={value} ref={value === 'yes' ? yes : undefined}
              className={(choice || current?.choice) === value ? 'chosen' : 'quiet'} aria-pressed={(choice || current?.choice) === value}
              disabled={busy} onClick={() => { setChoice(value); setError('') }}>
              {label}
            </button>
          ))}
        </div>
      </div>
    </section>
  )
}
