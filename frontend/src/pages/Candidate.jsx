import { useEffect, useState } from 'react'
import * as api from '../api.js'

const OUTCOMES = { met: 'Met', 'not met': 'Not met', unclear: 'Unclear' }

export default function Candidate({ id }) {
  const [candidate, setCandidate] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [pasted, setPasted] = useState('')

  const load = () => api.getCandidate(id).then(setCandidate)

  useEffect(() => {
    load().catch((problem) => setError(problem.message))
  }, [id])

  // While the check is waiting or running, look again every couple of seconds.
  const pending = candidate?.status === 'waiting' || candidate?.status === 'in progress'
  useEffect(() => {
    if (!pending) return
    const timer = setTimeout(() => load().catch((problem) => setError(problem.message)), 2000)
    return () => clearTimeout(timer)
  }, [candidate])

  async function act(action) {
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (problem) {
      setError(problem.message)
    }
    await load().catch((problem) => setError(problem.message))
    setBusy(false)
  }

  const retry = () => act(() => api.retryCheck(id))
  const paste = (event) => {
    event.preventDefault()
    act(() => api.pasteText(id, pasted))
  }

  if (!candidate) return error ? <p role="alert">{error}</p> : <p>Loading…</p>

  const { status, version, latest_version: latest } = candidate

  return (
    <>
      <p><a href={`/jobs/${candidate.job_id}`}>← {candidate.job_title}</a></p>
      <h1>{candidate.name || candidate.file_name}</h1>
      <p className="hint">
        {candidate.file_name} · rules version {version}
        {candidate.pasted_by && ` · text pasted by ${candidate.pasted_by}, not read from the file`}
      </p>
      {latest > version && <p className="warning">The rules are now version {latest}. This result is for version {version}.</p>}
      {error && <p role="alert">{error}</p>}

      {status === 'needs text' && (
        <div className="warning">
          <p><strong>This CV could not be read, so there is no result.</strong> It has not been judged.</p>
          <p>{candidate.error}</p>
          <form onSubmit={paste}>
            <label>
              Paste the text of the CV
              <textarea rows="10" value={pasted} onChange={(e) => setPasted(e.target.value)} />
            </label>
            <button disabled={busy}>Check this text</button>
          </form>
        </div>
      )}

      {status === 'failed' && (
        <div className="warning">
          <p><strong>The check did not finish.</strong> This is not a judgement on the candidate.</p>
          <p>{candidate.error}</p>
          <button onClick={retry} disabled={busy}>Try again</button>
        </div>
      )}

      {pending && <p className="next">{status === 'waiting' ? 'This CV is waiting to be checked.' : 'This CV is being checked.'} The page updates by itself.</p>}

      {status === 'done' && (
        <>
          {candidate.warnings.map((warning) => <p className="warning" key={warning}>{warning}</p>)}
          <table>
            <thead>
              <tr><th>Rule</th><th>Result and reason</th><th>Line from the CV</th></tr>
            </thead>
            <tbody>
              {candidate.results.map((result, index) => (
                <tr key={index}>
                  <td>
                    {result.rule}
                    <div className="hint">{result.kind === 'must' ? 'Must have' : 'Good to have'}</div>
                  </td>
                  <td>
                    <span className={`outcome ${result.outcome.replace(' ', '-')}`}>{OUTCOMES[result.outcome]}</span>
                    <div>{result.reason}</div>
                    {result.flag && <div className="flag">⚠ {result.flag}</div>}
                  </td>
                  <td>{result.quote ? <q className="pasted">{result.quote}</q> : <span className="hint">No line</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {candidate.to_ask?.length > 0 && (
            <>
              <h2>To be asked in the interview</h2>
              <ul>
                {candidate.to_ask.map((item) => (
                  <li key={item.rule}><span>{item.rule}</span> <span className="hint">{item.question}</span></li>
                ))}
              </ul>
            </>
          )}
          <p className="next">
            Every line shown was found in the CV. Whether it proves the rule is for you to judge.
          </p>
        </>
      )}

      {candidate.hidden_text && (
        <details>
          <summary>What the AI saw</summary>
          <p className="hint">Personal details are replaced by markers such as [NAME_1]. Check that nothing was missed.</p>
          <p className="pasted box">{candidate.hidden_text}</p>
        </details>
      )}
    </>
  )
}
