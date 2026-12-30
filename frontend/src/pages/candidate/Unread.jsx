import { useState } from 'react'
import { Button, Problem } from '../../ui.jsx'

/** Instead of the CV when there is nothing to mark yet: unreadable, failed, or still being checked. */
export default function Unread({ candidate, hidden, onPaste }) {
  const [text, setText] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function paste(event) {
    event.preventDefault()
    if (!text.trim()) return setError('Paste the text of the CV first.')
    setBusy(true)
    setError('')
    try {
      await onPaste(text)
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  if (candidate.status === 'needs text') {
    return (
      <form className="paper unread" hidden={hidden} onSubmit={paste}>
        <h2>This CV could not be read</h2>
        <p>{candidate.error} This person has not been judged. {candidate.applied_contact ? `Ask them for a PDF or Word file with real text (${candidate.applied_contact}), and paste its text here.` : `Open ${candidate.file_name} on your computer and paste its text here.`}</p>
        {candidate.is_sample && <p>The sample is a picture of a page: <a href="/api/sample/scan" target="_blank" rel="noreferrer">Open the scan</a> and type a few of its lines.</p>}
        <label>
          Text of the CV
          <textarea rows="10" value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        <Problem>{error}</Problem>
        <Button busy={busy} working="Saving…">Check this text</Button>
      </form>
    )
  }
  return (
    <div className="paper unread" hidden={hidden} role="status">
      {candidate.status === 'failed' ? (
        <><h2>The check did not finish</h2><p>{candidate.error} This says nothing about the candidate. Press Try the check again.</p></>
      ) : (
        <><h2>{candidate.status === 'waiting' ? 'Waiting to be checked' : 'Scout is reading this CV'}</h2><p>The page updates by itself.</p></>
      )}
    </div>
  )
}
