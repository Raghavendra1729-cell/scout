import { useEffect, useRef, useState } from 'react'
import * as api from '../../api.js'
import { Button, Problem } from '../../ui.jsx'

const ready = (decided) => [
  decided ? 'Who decided, when, and why?' : 'Who approved the rules, and when?',
  'Which rules are not proven, and why?',
  'What did the chat add to the CV?',
]

/** A panel at the side, so the CV stays in view. Answers come only from the saved record. */
export default function AskWhy({ candidate, onClose, onAsked }) {
  const [question, setQuestion] = useState('')
  const [asked, setAsked] = useState('')
  const [found, setFound] = useState(null)
  const [error, setError] = useState('')
  const box = useRef(null)
  const busy = asked && !found && !error

  useEffect(() => box.current?.focus(), [])

  async function ask(words) {
    if (!words.trim()) return setError('Write a question first.')
    setAsked(words)
    setFound(null)
    setError('')
    try {
      setFound(await api.askWhy(candidate.id, words))
      onAsked()
    } catch (problem) {
      setError(problem.message)
    }
  }

  return (
    <aside className="ask" aria-label="Ask why" onKeyDown={(e) => e.key === 'Escape' && onClose()}>
      <div className="ask-top">
        <h2>Ask why</h2>
        <button type="button" className="plain" onClick={onClose}>Close</button>
      </div>
      <p className="hint">Answered only from what is saved about {candidate.name || 'this person'}.</p>
      <ul className="ready">
        {ready(candidate.decisions?.length > 0).map((words) => (
          <li key={words}><button type="button" className="quiet" disabled={!!busy} onClick={() => ask(words)}>{words}</button></li>
        ))}
      </ul>
      <form onSubmit={(e) => { e.preventDefault(); ask(question) }}>
        <label>Your question<input ref={box} value={question} maxLength={500} onChange={(e) => setQuestion(e.target.value)} /></label>
        <Button busy={!!busy} working="Reading the record…">Ask</Button>
      </form>
      <Problem>{error}</Problem>
      <div aria-live="polite">
        {found && (
          <div className="answer">
            <h3>{asked}</h3>
            <p>{found.answer}</p>
            {found.warning && <p className="note">{found.warning}</p>}
            {found.entries.length > 0 && (
              <details>
                <summary>From {found.entries.length === 1 ? 'this entry' : `these ${found.entries.length} entries`} in the record</summary>
                <ul>{found.entries.map((entry) => <li key={entry.number}>{entry.text}</li>)}</ul>
                <p className="hint">Times are UTC.</p>
              </details>
            )}
            {!found.recorded && <p className="hint">Scout does not guess. The History tab shows everything that is saved.</p>}
          </div>
        )}
      </div>
    </aside>
  )
}
