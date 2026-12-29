import { useEffect, useState } from 'react'
import * as api from '../api.js'

const OUTCOMES = { met: 'Met', 'not met': 'Not met', unclear: 'Unclear' }
const CHOICES = { yes: 'Yes', no: 'No' }
const when = (value) => new Date(value).toLocaleString()
const WHAT = {
  'job added': () => 'added the job',
  'rules approved': (e) => `approved rules version ${e.version}`,
  'cv uploaded': (e) => `uploaded ${e.file_name || 'the CV'}`,
  'cv unreadable': () => 'could not read the CV',
  'text pasted': () => 'pasted the text of the CV',
  'cv checked': (e) => `checked the CV against rules version ${e.version ?? '?'}`,
  'cv check failed': () => 'could not finish the check',
  'check interrupted': () => 'was cut off while checking',
  'retry requested': () => 'asked for the check to be tried again',
  decided: (e) => `decided ${CHOICES[e.choice]}`,
}

function Decision({ decisions = [], latest, onSave }) {
  const [choice, setChoice] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [warning, setWarning] = useState('')
  const [current, ...earlier] = decisions

  async function save(event, keep = false) {
    event.preventDefault()
    if (!choice) return setError('Choose yes or no.')
    if (!reason.trim()) return setError('Write the reason for your decision.')
    setBusy(true)
    setError('')
    try {
      const found = await onSave(choice, reason, keep)
      setWarning(found ?? '')
      if (!found) {
        setChoice('')
        setReason('')
      }
    } catch (problem) {
      setError(problem.message)
    }
    setBusy(false)
  }

  return (
    <section>
      <h2>Your decision</h2>
      {current && (
        <p className="box">
          <strong>Decided {CHOICES[current.choice]} by {current.decided_by}</strong> on {when(current.decided_at)}.
          <br />{current.reason}
        </p>
      )}
      {current && latest > current.version && (
        <p className="warning">The rules changed after this decision. It was made on version {current.version}.</p>
      )}
      {earlier.map((d) => (
        <p className="hint" key={d.decided_at + d.reason}>Earlier: {CHOICES[d.choice]} by {d.decided_by} on {when(d.decided_at)}. {d.reason}</p>
      ))}
      <form onSubmit={save}>
        <p>{current ? 'Change the decision:' : 'Should this person go ahead?'}</p>
        {Object.entries(CHOICES).map(([value, label]) => (
          <label className="check" key={value}>
            <input type="radio" name="choice" checked={choice === value} onChange={() => setChoice(value)} /> {label}
          </label>
        ))}
        <label>
          Reason
          <textarea rows="2" maxLength={2000} value={reason} onChange={(e) => { setReason(e.target.value); setWarning('') }} />
        </label>
        {error && <p role="alert">{error}</p>}
        {warning ? (
          <div className="warning">
            <p><strong>This reason may be unfair, so it is not saved yet.</strong> {warning}</p>
            <p>Change the reason above, or keep it. Either way the warning stays in the record.</p>
            <button type="button" className="quiet" disabled={busy} onClick={(e) => save(e, true)}>Keep this reason and save</button>
          </div>
        ) : (
          <button disabled={busy}>Save decision</button>
        )}
      </form>
    </section>
  )
}

function History({ entries = [] }) {
  if (!entries.length) return null
  return (
    <section>
      <h2>History</h2>
      <ol aria-label="History">
        {entries.map((entry, index) => (
          <li key={index}>
            <span className="hint">{when(entry.at)}</span> {entry.actor} {(WHAT[entry.action] ?? (() => entry.action))(entry)}
            {entry.why && <div>{entry.why}</div>}
            {entry.results && (
              <details>
                <summary>What that check found</summary>
                <ul>
                  {entry.results.map((r) => (
                    <li key={r.rule}>
                      {r.rule}: <strong>{OUTCOMES[r.outcome]}</strong>. {r.reason} {r.quote && <q>{r.quote}</q>} {r.flag && <span className="flag">⚠ {r.flag}</span>}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </li>
        ))}
      </ol>
    </section>
  )
}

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
                    {result.kept_from && <div className="hint">Kept from the check for rules version {result.kept_from}: the rule did not change.</div>}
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

      <Decision decisions={candidate.decisions} latest={latest}
        onSave={async (choice, reason, keep) => {
          const answer = await api.decide(id, choice, reason, candidate.seen, keep)
          if (!answer.warning) await load()
          return answer.warning
        }} />

      <History entries={candidate.history} />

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
