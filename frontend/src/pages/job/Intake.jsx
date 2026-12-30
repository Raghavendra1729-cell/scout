import { useEffect, useState } from 'react'
import * as api from '../../api.js'
import { Button, Problem } from '../../ui.jsx'

/** Scout's questions about a new job. Unanswered ones are fine. */
export default function Intake({ id, known, onDrafted, onManual }) {
  const [questions, setQuestions] = useState(known ?? null)
  const [answers, setAnswers] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  function ask() {
    setError('')
    api.askQuestions(id).then((answer) => setQuestions(answer.questions)).catch((problem) => setError(problem.message))
  }
  useEffect(() => { if (!questions) ask() }, [id])

  async function draft(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api.draftRules(id, questions.map((_, i) => answers[i] ?? ''))
      await onDrafted()
    } catch (problem) {
      setError(problem.message)
      setBusy(false)
    }
  }

  return (
    <form className="intake" onSubmit={draft}>
      <h2>{questions?.length === 0 ? 'Scout has no questions' : 'A few questions before Scout drafts the rules'}</h2>
      {!questions && !error && <p role="status"><span className="spin" aria-hidden="true" /> Scout is reading the job description…</p>}
      {questions?.length === 0 && <p>The description says enough.</p>}
      {questions?.length > 0 && <p className="hint">Leave one empty if it does not matter.</p>}
      {questions?.map((question, index) => (
        <label key={question}>
          {question}
          <input value={answers[index] ?? ''} maxLength={2000}
            onChange={(e) => setAnswers(Object.assign([...answers], { [index]: e.target.value }))} />
        </label>
      ))}
      <Problem>{error && questions ? `${error} Your answers are still here. You can also write the rules yourself.` : error}</Problem>
      <div className="buttons">
        {questions && <Button busy={busy} working="Drafting, this can take up to a minute…">Draft the rules</Button>}
        {!questions && error && <button type="button" onClick={ask}>Try again</button>}
        <button type="button" className="quiet" disabled={busy} onClick={onManual}>Write the rules myself</button>
      </div>
    </form>
  )
}
